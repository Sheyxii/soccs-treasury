"""Unused policies are editable; financial history is never removed."""
from datetime import date
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import AcademicYear, AuditLog
from app.finance.services import decide_transaction
from tests.test_foundation import login
from tests.test_treasury import records, submit, officer, post


def policy(**changes):
    return dict(dict(starts_on='2028-07-01', ends_on='2029-05-15', fee='300',
                     soccs_percent='40', ituh_percent='30', css_percent='30'), **changes)


def test_edit_and_delete_unused_year(app, client, records):
    login(client)
    year_id = records['academic_year_id']
    path = f'/settings/years/{year_id}'
    assert client.get(path + '/edit').status_code == 200
    response = post(client, path + '/edit', policy(name='wrong-name'), path + '/edit')
    assert 'Academic year updated.' in response.text
    with app.app_context():
        year = db.session.get(AcademicYear, year_id)
        assert year.name == '2028-2029' and year.fee == Decimal('300')
        assert db.session.scalar(db.select(AuditLog.id).where(AuditLog.action == 'academic_year.updated'))
    assert client.get(path + '/delete').status_code == 405
    assert client.post(path + '/delete').status_code == 400
    assert 'Unused academic year deleted.' in post(client, path + '/delete', {}, '/settings').text
    with app.app_context():
        assert db.session.get(AcademicYear, year_id) is None
        assert db.session.scalar(db.select(AuditLog.id).where(AuditLog.action == 'academic_year.deleted'))


@pytest.mark.parametrize('status', ['Pending', 'Approved', 'Rejected'])
def test_used_year_cannot_be_edited_or_deleted(app, client, records, status):
    with app.app_context():
        tx = submit('coordinator', **records)
        if status != 'Pending':
            decide_transaction(tx.id, officer('treasurer'), 'approve' if status == 'Approved' else 'reject', 'Reviewed')
        db.session.commit()
    login(client)
    path = f'/settings/years/{records["academic_year_id"]}'
    assert 'Locked' in client.get('/settings').text
    assert 'cannot be edited' in post(client, path + '/edit', policy(), '/settings').text
    assert 'cannot be deleted' in post(client, path + '/delete', {}, '/settings').text
    with app.app_context():
        year = db.session.get(AcademicYear, records['academic_year_id'])
        assert year.name == '2026-2027' and year.fee == Decimal('250')


def test_edit_validation_preserves_original(app, client, records):
    with app.app_context():
        db.session.add(AcademicYear(name='2028-2029', starts_on=date(2028, 7, 1), ends_on=date(2029, 5, 15),
                                   fee=250, soccs_percent=40, ituh_percent=30, css_percent=30))
        db.session.commit()
    login(client)
    path = f'/settings/years/{records["academic_year_id"]}/edit'
    for data, message in [
        (policy(), 'overlap'),
        (policy(soccs_percent='50'), 'total 100%'),
        (policy(ends_on='2030-05-15'), 'consecutive years'),
        (policy(ends_on='2027-05-15'), 'End date must be'),
    ]:
        response = post(client, path, data, path)
        assert message in response.text
        assert 'value="300"' in response.text
    # The year does not overlap itself when only its fee changes.
    assert 'Academic year updated.' in post(client, path, policy(starts_on='2026-01-01', ends_on='2027-12-31'), path).text
    with app.app_context():
        year = db.session.get(AcademicYear, records['academic_year_id'])
        assert year.name == '2026-2027' and year.fee == Decimal('300')


@pytest.mark.parametrize('role', ['coordinator', 'auditor', 'president', 'adviser'])
def test_only_treasurer_manages_years(client, records, role):
    login(client, role)
    path = f'/settings/years/{records["academic_year_id"]}'
    assert client.get(path + '/edit').status_code == 403
    assert post(client, path + '/edit', policy()).status_code == 403
    assert post(client, path + '/delete', {}).status_code == 403
