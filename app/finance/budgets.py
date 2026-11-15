"""Budget plans and auditable category allocations."""
from decimal import Decimal
from flask import render_template, redirect, url_for, flash, abort, request
from flask_login import current_user
from app.extensions import db
from app.models import Budget, BudgetCategory, OfficePolicy, record_audit
from app.finance import bp
from app.finance.forms import BudgetForm, CategoryForm, ConfirmForm
from app.finance.routes import allow, save
from app.finance.services import get_available_budget_funds


def _lock_allocations():
    # End the read-only authentication transaction before taking the shared
    # write lock, so MySQL also gets a fresh snapshot after a competing save.
    db.session.rollback()
    db.session.execute(db.update(OfficePolicy).where(OfficePolicy.id == 1)
                       .values(id=OfficePolicy.id))


def _blocked(budget, message):
    record_audit('budget.allocation_blocked', current_user,
                 record=f'budget:{budget.id}', remarks=message[:255])
    save()
    flash(message, 'danger')


@bp.get('/budgets')
@allow('budgets.manage', 'budgets.view')
def budgets():
    budgets = db.session.scalars(db.select(Budget).order_by(Budget.starts_on.desc())).all()
    return render_template('finance/budgets.html', budgets=budgets,
                           available_funds=get_available_budget_funds())


@bp.route('/budgets/new', methods=['GET', 'POST'])
@allow('budgets.manage')
def budget_form():
    form = BudgetForm()
    if form.validate_on_submit():
        budget = Budget(**{key: getattr(form, key).data for key in ('name', 'kind', 'starts_on', 'ends_on')})
        db.session.add(budget)
        record_audit('budget.created', current_user, record='budget', remarks=budget.name)
        if save():
            return redirect(url_for('finance.budget_detail', budget_id=budget.id))
    return render_template('finance/form.html', form=form, fields=['name', 'kind', 'starts_on', 'ends_on'], title='Create budget', subtitle='Plan a semester or event, then allocate funds by category.', cancel=url_for('finance.budgets'), available_funds=get_available_budget_funds())


@bp.get('/budgets/<int:budget_id>')
@allow('budgets.manage', 'budgets.view')
def budget_detail(budget_id):
    budget = db.get_or_404(Budget, budget_id)
    return render_template('finance/budget.html', budget=budget, form=CategoryForm(), status_form=ConfirmForm(),
                           available_funds=get_available_budget_funds())


@bp.post('/budgets/<int:budget_id>/status')
@allow('budgets.manage')
def budget_status(budget_id):
    """Close a finished budget (no new expenses) or reopen it. Records are never removed."""
    form = ConfirmForm()
    if not form.validate_on_submit():
        abort(400)
    _lock_allocations()
    budget = db.get_or_404(Budget, budget_id)
    available = get_available_budget_funds(exclude_budget_id=budget.id)
    if not budget.active and budget.remaining > max(available, Decimal('0.00')):
        _blocked(budget, f'Cannot allocate ₱{budget.remaining:,.2f}. Only ₱{max(available, Decimal("0.00")):,.2f} is unallocated.')
        return redirect(url_for('finance.budget_detail', budget_id=budget.id))
    budget.active = not budget.active
    record_audit('budget.reopened' if budget.active else 'budget.closed', current_user, record=f'budget:{budget.id}', remarks=budget.name)
    if save():
        flash(f'{budget.name} was reopened. New expenses can be recorded against it.' if budget.active
              else f'{budget.name} was closed. It stays in reports, but new expenses cannot be recorded against it.', 'success')
    return redirect(url_for('finance.budget_detail', budget_id=budget.id))


@bp.post('/budgets/<int:budget_id>/categories')
@bp.route('/budgets/<int:budget_id>/categories/<int:category_id>', methods=['GET', 'POST'])
@allow('budgets.manage')
def category_form(budget_id, category_id=None):
    if request.method == 'POST':
        _lock_allocations()
    budget = db.get_or_404(Budget, budget_id)
    category = db.get_or_404(BudgetCategory, category_id) if category_id else None
    if category_id and category.budget_id != budget_id:
        abort(404)
    form = CategoryForm(obj=category if category_id else None)
    before = category.allocated if category else Decimal('0.00')
    spent = category.spent if category else Decimal('0.00')
    available = get_available_budget_funds(exclude_budget_id=budget.id)
    # This category's ceiling includes its posted spending; other categories
    # in the same budget remain part of the proposed whole-budget commitment.
    ceiling = max(available, Decimal('0.00')) - (budget.allocated - before) + budget.spent
    if form.validate_on_submit():
        if form.allocated.data < spent:
            _blocked(budget, 'Allocation cannot be reduced below posted spending.')
        elif form.allocated.data > before and (form.allocated.data > ceiling or available < 0):
            _blocked(budget, f'Cannot allocate ₱{form.allocated.data:,.2f}. Only ₱{max(ceiling, Decimal("0.00")):,.2f} is unallocated.')
        else:
            if category is None:
                category = BudgetCategory(budget=budget)
            category.name, category.allocated = form.name.data.strip(), form.allocated.data
            db.session.add(category)
            record_audit('budget.category_updated' if category_id else 'budget.category_created', current_user,
                         record=f'budget:{budget.id}', remarks=f'{category.name}: {before or 0} -> {category.allocated}')
            if save():
                flash('Budget category saved.', 'success')
                return redirect(url_for('finance.budget_detail', budget_id=budget.id))
    return render_template('finance/form.html', form=form, fields=['name', 'allocated'], title='Edit allocation' if category_id else 'Add category', subtitle=budget.name, cancel=url_for('finance.budget_detail', budget_id=budget.id), available_funds=max(ceiling, Decimal('0.00')))
