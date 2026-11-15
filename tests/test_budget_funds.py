"""Funding limits use posted SOCCS shares and lifetime budget commitments."""
from datetime import date
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import Budget, BudgetCategory, Member, AuditLog
from app.finance.services import get_available_budget_funds, totals
from tests.test_treasury import records, submit, post
from tests.test_foundation import login


@pytest.fixture
def funded(app, client, records):
    with app.app_context():
        category = db.session.get(BudgetCategory, records['category_id'])
        category.allocated = Decimal('0')
        submit(**records)
        member = Member(student_number='2026-0002', full_name='Second Member',
                        program='CS', year_level=1, section='A')
        db.session.add(member)
        db.session.flush()
        submit(member_id=member.id, academic_year_id=records['academic_year_id'])
        db.session.commit()
        budget_id = category.budget_id
        assert totals()['gross'] == Decimal('500')
        assert totals()['soccs'] == Decimal('200')
    login(client)
    return budget_id, records['category_id']


def allocate(client, funded, amount, edit=False):
    budget_id, category_id = funded
    path = f'/budgets/{budget_id}/categories'
    if edit:
        path += f'/{category_id}'
    return post(client, path, dict(name='Supplies', allocated=amount), f'/budgets/{budget_id}')


@pytest.mark.parametrize('amount,accepted', [('199.99', True), ('200.00', True), ('200.01', False), ('500.00', False)])
def test_allocation_limits(app, client, funded, amount, accepted):
    response = allocate(client, funded, amount)
    assert ('Budget category saved.' in response.text) is accepted
    with app.app_context():
        created = db.session.scalar(db.select(BudgetCategory).where(BudgetCategory.name == 'Supplies'))
        assert (created is not None) is accepted
        if not accepted:
            assert f'value="{amount}"' in response.text
            assert 'Only ₱200.00 is unallocated.' in response.text
            audit = db.session.scalar(db.select(AuditLog).where(AuditLog.action == 'budget.allocation_blocked'))
            assert 'Cannot allocate' in audit.remarks
            assert get_available_budget_funds() == Decimal('200')


def test_edit_up_down_and_release_to_zero(app, client, funded):
    for amount in ('100', '200', '150', '0'):
        assert 'Budget category saved.' in allocate(client, funded, amount, edit=True).text
    assert 'Cannot allocate' in allocate(client, funded, '200.01', edit=True).text
    with app.app_context():
        assert db.session.get(BudgetCategory, funded[1]).allocated == 0


def test_other_budgets_and_same_budget_categories_reserve_funds(app, client, funded):
    with app.app_context():
        budget = Budget(name='Other event', kind='Event', starts_on=date(2026, 1, 1), ends_on=date(2027, 12, 31))
        db.session.add(BudgetCategory(budget=budget, name='Other', allocated=Decimal('50')))
        db.session.add(BudgetCategory(budget_id=funded[0], name='Sibling', allocated=Decimal('25')))
        db.session.commit()
        assert get_available_budget_funds() == Decimal('125')
        assert get_available_budget_funds(funded[0]) == Decimal('150')
    assert 'Cannot allocate' in allocate(client, funded, '125.01', edit=True).text
    assert 'Budget category saved.' in allocate(client, funded, '125', edit=True).text


def test_posted_spending_and_unfunded_decreases(app, client, funded):
    with app.app_context():
        category = db.session.get(BudgetCategory, funded[1])
        category.allocated = Decimal('100')
        submit(kind='Expense', amount=50, category_id=category.id, reference='TEST-SPEND')
        db.session.commit()
        assert get_available_budget_funds() == Decimal('100')
        category.allocated = Decimal('7000')  # Existing legacy over-allocation.
        db.session.commit()
    for path in ('/budgets', f'/budgets/{funded[0]}', '/reports'):
        response = client.get(path)
        assert response.status_code == 200 and 'Unfunded' in response.text
    assert 'Budget category saved.' in allocate(client, funded, '6000', edit=True).text
    assert 'Cannot allocate' in allocate(client, funded, '6000.01', edit=True).text
    assert 'below posted spending' in allocate(client, funded, '49.99', edit=True).text
    assert 'Budget category saved.' in allocate(client, funded, '50', edit=True).text
    with app.app_context():
        assert get_available_budget_funds() == Decimal('150')


def test_closed_budgets_release_funds_and_reopening_checks_limit(app, client, funded):
    assert 'Budget category saved.' in allocate(client, funded, '200', edit=True).text
    path = f'/budgets/{funded[0]}'
    post(client, path + '/status', {}, path)
    with app.app_context():
        assert get_available_budget_funds() == Decimal('200')
        other = Budget(name='Another', kind='Event', starts_on=date(2026, 1, 1), ends_on=date(2027, 12, 31))
        db.session.add(BudgetCategory(budget=other, name='Reserved', allocated=Decimal('200')))
        db.session.commit()
    assert 'Cannot allocate' in post(client, path + '/status', {}, path).text
    with app.app_context():
        assert not db.session.get(Budget, funded[0]).active
    assert 'Budget category saved.' in allocate(client, funded, '0', edit=True).text
    assert 'was reopened' in post(client, path + '/status', {}, path).text


def test_commitments_clamp_per_budget_and_ignore_pending_expenses(app, client, funded):
    with app.app_context():
        category = db.session.get(BudgetCategory, funded[1])
        category.allocated = Decimal('100')
        db.session.add(BudgetCategory(budget_id=funded[0], name='Sibling', allocated=Decimal('100')))
        submit(kind='Expense', amount=150, category_id=category.id, reference='PENDING')
        db.session.commit()
        assert get_available_budget_funds() == 0  # Pending expenses do not release commitments.
        # Simulate a legacy allocation below previously posted spending.
        from app.models import Transaction
        from app.finance.services import decide_transaction
        from tests.test_treasury import officer
        pending = db.session.scalar(db.select(Transaction).where(Transaction.kind == 'Expense'))
        decide_transaction(pending.id, officer('treasurer'), 'approve', 'Approved overspend')
        db.session.commit()
        assert get_available_budget_funds() == 0  # 50 cash minus 50 whole-budget remaining.
        category.allocated = Decimal('0')
        db.session.commit()
        assert get_available_budget_funds() == Decimal('50')  # Negative remaining clamps to zero.
