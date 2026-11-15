"""Confirmed annual fee policies; used policies are immutable."""
from flask import render_template, redirect, url_for, flash, abort
from flask_login import current_user
from app.extensions import db
from app.models import AcademicYear, Transaction, Payment, OfficePolicy, record_audit
from app.finance import bp
from app.finance.forms import YearForm, ConfirmForm
from app.finance.routes import allow, save
from app.finance.services import today


YEAR_FIELDS = ('name', 'starts_on', 'ends_on', 'fee', 'soccs_percent', 'ituh_percent', 'css_percent')


def used_year_ids():
    """Pending and rejected requests also keep their original policy context."""
    return set(db.session.scalars(db.select(Transaction.academic_year_id).where(
        Transaction.academic_year_id.is_not(None)))) | set(db.session.scalars(db.select(Payment.academic_year_id)))


def valid_year_policy(form, exclude_id=None):
    if form.soccs_percent.data + form.ituh_percent.data + form.css_percent.data != 100:
        flash('SOCCS, ITUH and CSS percentages must total 100%.', 'danger')
        return False
    if form.ends_on.data.year != form.starts_on.data.year + 1:
        flash('Academic year must contain consecutive years.', 'danger')
        return False
    overlap = db.select(AcademicYear.id).where(
        AcademicYear.starts_on <= form.ends_on.data, AcademicYear.ends_on >= form.starts_on.data)
    duplicate = db.select(AcademicYear.id).where(AcademicYear.name == form.name.data)
    if exclude_id is not None:
        overlap = overlap.where(AcademicYear.id != exclude_id)
        duplicate = duplicate.where(AcademicYear.id != exclude_id)
    if db.session.scalar(overlap):
        flash('Academic year dates overlap an existing year.', 'danger')
        return False
    if db.session.scalar(duplicate):
        flash('An academic year with this name already exists.', 'danger')
        return False
    return True


@bp.route('/settings', methods=['GET', 'POST'])
@allow('budgets.manage')
def settings():
    form = YearForm()
    if form.validate_on_submit() and valid_year_policy(form):
        year = AcademicYear(**{key: getattr(form, key).data for key in YEAR_FIELDS})
        db.session.add(year)
        record_audit('academic_year.created', current_user, record=year.name, remarks=f'Fee {year.fee}; SOCCS {year.soccs_percent}%, ITUH {year.ituh_percent}%, CSS {year.css_percent}%')
        if save():
            flash('Academic year and fee policy saved.', 'success')
            return redirect(url_for('finance.settings'))
    years = db.session.scalars(db.select(AcademicYear).order_by(AcademicYear.starts_on.desc())).all()
    return render_template('finance/settings.html', form=form, years=years, policy=db.session.get(OfficePolicy, 1),
                           used_year_ids=used_year_ids(), delete_form=ConfirmForm(), today=today())


@bp.route('/settings/years/<int:year_id>/edit', methods=['GET', 'POST'])
@allow('budgets.manage')
def year_edit(year_id):
    year = db.get_or_404(AcademicYear, year_id)
    if year.id in used_year_ids():
        flash('This academic year has payment records or requests and cannot be edited. Create a new year for a new policy.', 'warning')
        return redirect(url_for('finance.settings'))
    form = YearForm(obj=year)
    if form.validate_on_submit() and valid_year_policy(form, exclude_id=year.id):
        before = f'{year.name}; {year.starts_on} to {year.ends_on}; fee {year.fee}; shares {year.soccs_percent}/{year.ituh_percent}/{year.css_percent}'
        for key in YEAR_FIELDS:
            setattr(year, key, getattr(form, key).data)
        record_audit('academic_year.updated', current_user, record=f'year:{year.id}',
                     remarks=f'{before} -> {year.name}; {year.starts_on} to {year.ends_on}; fee {year.fee}; shares {year.soccs_percent}/{year.ituh_percent}/{year.css_percent}'[:255])
        if save():
            flash('Academic year updated.', 'success')
            return redirect(url_for('finance.settings'))
    return render_template('finance/form.html', form=form, fields=list(YEAR_FIELDS), title='Edit academic year',
                           subtitle='Unused years can be corrected. The academic year is generated from its dates.',
                           cancel=url_for('finance.settings'))


@bp.post('/settings/years/<int:year_id>/delete')
@allow('budgets.manage')
def year_delete(year_id):
    if not ConfirmForm().validate_on_submit():
        abort(400)
    year = db.get_or_404(AcademicYear, year_id)
    if year.id in used_year_ids():
        flash('This academic year has payment records or requests and cannot be deleted. Keep it for historical reports.', 'warning')
    else:
        record_audit('academic_year.deleted', current_user, record=f'year:{year.id}',
                     remarks=f'{year.name}; {year.starts_on} to {year.ends_on}; fee {year.fee}; shares {year.soccs_percent}/{year.ituh_percent}/{year.css_percent}')
        db.session.delete(year)
        if save():
            flash('Unused academic year deleted.', 'success')
    return redirect(url_for('finance.settings'))
