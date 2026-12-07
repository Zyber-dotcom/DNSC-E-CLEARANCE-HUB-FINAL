# Clearance deadline and the Philippine holiday calendar (Step 21, R6)

## The rule
The clearance deadline is set by the administrator with a **start date** and a **deadline date**.
- The deadline date must be **after** the start date.
- The deadline date must be a **working day**: Monday to Friday that is **not** a Philippine holiday or special non-working day.
- The dashboards say "Due today" on the deadline date; after it, "Past due by N working days".
- "Today" is always the date in the Philippines (UTC+8), whatever time zone the server computer uses.
- The `working_days_remaining` count is the number of working days from today to the deadline.

Example with the current files: start Mon 23 Nov 2026, deadline Wed 9 Dec 2026. Nov 30 (Bonifacio Day) and Dec 8 (Feast of the Immaculate Conception) are skipped, along with weekends, so the working_days count is 10.

## The two files you edit (in `app/reference/`)
The Hub reads both files on every request, so a saved change shows up immediately. No restart is needed.

**`clearance_period.json`** (placeholder values: replace them with the college's real clearance period)
```json
{ "label": "Clearance period", "start_date": "2026-11-23", "deadline_date": "2026-12-09" }
```
- `start_date` must look like `2026-11-23` (YYYY-MM-DD format)
- `deadline_date` must look like `2026-12-09` (YYYY-MM-DD format) and must be after `start_date`
- `deadline_date` must be a working day (weekday, not a holiday)

**For backward compatibility**: old files with `working_days` instead of `deadline_date` still work. The deadline date is computed from `start_date + working_days`, counting only weekdays and excluding holidays.

**`holidays_ph.json`** is a list of `{ "date", "name", "kind", "source" }`. To add a day (a new proclamation, or a local Davao del Norte
holiday), add one more line in the same format and save. `kind` is `REGULAR`, `SPECIAL_NON_WORKING` or `LOCAL`.
If you add a year, add it to `covered_years` as well. If a deadline reaches into a year that is not covered, the dashboards show a warning.

If either file has a mistake (a bad date, a missing comma), the deadline card is hidden, the rest of the Hub keeps working, and the
server log says which file and what is wrong. `python -m tests.test_deadline` also checks both files.

## Where the holiday dates come from
| Year | Source | Notes |
|---|---|---|
| 2026 | Proclamation No. 1006 (s. 2025), released Sep 2025, text at lawphil.net (checked against the proclamation) | 10 regular holidays, 4 special non-working days, plus 4 additional special non-working days |
| 2026 | Eid'l Fitr: Proclamation No. 1189 (s. 2026), holiday on Fri 20 Mar 2026. Eid'l Adha: Proclamation No. 1264 (s. 2026), holiday on Wed 27 May 2026 (both texts at lawphil.net) | Declared separately because they follow the Islamic calendar |
| 2027 | Proclamation No. 1427 (s. 2026), released Sep 2026, checked against the Inquirer and GMA News lists | Taken from news reports: please confirm against the Official Gazette |
| 2027 | Eid'l Fitr and Eid'l Adha | **Not proclaimed yet.** Add them when the Palace announces them |

Special **working** days (for example the EDSA People Power anniversary on 25 Feb) are normal working days and are deliberately not listed.
Both regular holidays and special non-working days are treated as non-working, because college offices are closed on both.
Local holidays (for example Davao del Norte or Tagum City anniversaries) are not included: add them as `LOCAL` if the college observes them.