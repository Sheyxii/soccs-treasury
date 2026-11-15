# Academic years and student progression

The Treasurer manages years in Fee settings. Unused years have Edit and Delete
actions. The year label is generated from its start and end dates. Dates cannot
overlap another year, years must be consecutive, and shares must total 100%.
Deletion requires confirmation and a CSRF-protected POST. Successful changes are
recorded in Audit history.

Any payment request or record (including pending or rejected requests) locks the
year against editing and deletion. This preserves the meaning of existing
payments and receipts. A past year is not automatically deleted or reset.

## End-of-year workflow

1. Create a backup and review outstanding payment requests and expenses.
2. Add the next academic year with its collection dates, fee, and sharing policy.
3. Review continuing students in Members. Edit their year level and section only
   after confirming enrollment. Repeaters should not be promoted automatically.
4. Mark graduates and students who leave as inactive. Their payments and receipts
   remain available, and they leave the active unpaid list. Students with financial
   records cannot be deleted. An inactive student with no records can be deleted.
5. Add new students as new members. Reuse the existing member record for returning
   students rather than creating duplicate student numbers.
6. Record payments against the new academic year. Last year's payment does not
   count as payment for the new year. An old unpaid year does not create a new
   debt or automatically carry a balance forward.
7. Close completed event/semester budgets separately. Cash and budget commitments
   are lifetime totals; they do not reset when the academic year changes.

The current year is selected from today's date and the configured collection
periods. Between periods there may be no current year; explicitly select the
appropriate configured year when reviewing or recording payments. Payment dates
must fall within that year's collection period.

## Current limits and scalability

The current system supports multiple academic years of payment history, but
student profiles contain only the current year level, section, and active flag.
Historical Reports membership counts also use the current active student list,
even when an old academic year is selected. Consequently these counts can change
after graduation or intake. Financial amounts and payment-time identity snapshots
remain historical; the system is not yet a historical enrollment register.

For accurate year-by-year enrollment, the next data-model improvement is an
enrollment table with a unique student/academic-year pair, year level, section,
program, and enrollment status. A reviewed rollover workflow should copy the
roster into the new year, allow individual promotion/repeat/graduation decisions,
and prevent applying the rollover twice. Existing historical rosters cannot be
reconstructed reliably from current profiles alone and need reviewed source data.

Deployment currently uses one application process and serializes database
requests to protect posting and backup operations. No load benchmark establishes
a supported student count or concurrent-user limit. More years increase storage
and report work; student count alone does not determine capacity. For larger
deployments, profile report queries, paginate large result sets, test backup and
restore times, and replace process-wide serialization with tested database
transaction controls before adding multiple workers. Do not assume a multi-server
deployment is supported merely because MySQL is available.

## Manual checks

- Create an unused year, edit its dates and fee, and confirm the generated label.
- Try an overlapping period or shares that do not total 100%; changes must not save.
- Cancel Delete, then confirm Delete on an unused test year.
- With a payment request linked to a year, verify it displays Locked and direct
  edit/delete requests are refused.
- Confirm the successful edit/delete entries in Audit history.

No schema migration is required for these academic-year management changes.
