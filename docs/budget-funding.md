# Budget funding checks

Budget allocation uses lifetime posted SOCCS income (organization share only)
minus lifetime posted expenses, using the same `totals()` calculation as Reports.
Reports can filter a period; allocation availability always uses all dates.
Active budgets reserve `max(total allocation - lifetime spending, 0)` each.
Closed budgets reserve nothing. Reopening checks funding again.

Allocation is entered on categories. When editing one, the server excludes its
whole budget's old commitment and checks the proposed whole-budget remainder,
including unchanged sibling categories. Reductions remain allowed even when
legacy budgets are unfunded, provided the category stays at or above its posted
spending. Zero is allowed for an unspent category.

The edit form's available amount is the maximum total allocation for that category,
including its posted spending. Blocked saves preserve entered values and create
a `budget.allocation_blocked` audit entry. Existing active budgets with positive
commitments show **Unfunded** whenever active commitments exceed SOCCS funds;
the system does not assign arbitrary funding priority among budgets.

## Apply and run

Stop the running app, apply the migration, and restart:

```powershell
.\.venv\Scripts\python.exe -m flask --app app db upgrade
.\.venv\Scripts\python.exe run.py
```

The migration permits zero allocations; it does not change existing amounts.

## Manual verification

Use test records with two posted membership payments of PHP 250 each, a 40%
SOCCS share, no posted expenses, and no other active allocations.

1. Reports should show PHP 500 gross and PHP 200 SOCCS income. The budget form
   should show PHP 200 available to allocate.
2. Add a category allocated PHP 200: it saves. Edit it to PHP 200.01: it is
   rejected and the entered value stays visible. Check Audit history for the
   blocked attempt.
3. Edit it down to PHP 100, then back to PHP 200: both save. Attempt another
   category of PHP 0.01: it is rejected because the funds are already committed.
4. Post a PHP 50 expense to the category. Reduce its allocation to PHP 49.99:
   rejected. Reduce to PHP 50: accepted, with PHP 150 available for other allocations.
5. With existing over-allocated records, open Budgets, the budget detail, and
   Reports: pages load and display **Unfunded**. Reduce the allocation without
   going below spending: it saves even if the budget is still unfunded.
6. Close a funded budget, allocate the released funds elsewhere, then try to
   reopen it: reopening is rejected if its remaining commitment is no longer funded.

## Automated verification

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_budget_funds.py -q -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe scripts/test_mysql.py tests/test_budget_funds.py
```

The MySQL script creates and drops only a disposable test database.
