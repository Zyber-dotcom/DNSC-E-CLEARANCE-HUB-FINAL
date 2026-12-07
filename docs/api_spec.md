# Hub REST API specification (parts 1 to 4)

Base path `/api`. Bodies are JSON unless noted (such as CSV/XML report downloads). Every endpoint except `/health` and `/login` needs the header
`Authorization: Bearer <token>`. Errors always look like `{"error": {"code": "...", "message": "..."}}`.

| Method | Path | Who | Request | Success | Errors |
|---|---|---|---|---|---|
| GET | `/api/health` | anyone | none | 200 `{"status": "ok", ...}` | none |
| POST | `/api/login` | anyone | `{"username": "...", "password": "..."}` | 200 `{"token", "expires_at", "user"}` | 400 bad body, 401 wrong details, 413 body over 64 KB, 415 not JSON |
| POST | `/api/logout` | any logged-in user | none | 204 no body | 401 |
| GET | `/api/me` | any logged-in user | none | 200 `{"user_id", "username", "role", "student_id", "office_code"}` | 401 |
| GET | `/api/clearance/<student_id>` | student (own record only), staff, admin | none | 200 student, overall status, `offices`, `holds` | 400 bad number, 401, 403 not allowed, 404 unknown (staff and admin only) |
| GET | `/api/clearance` | staff (own office only), admin | `?status=HOLD\|CLEARED`, `?hold_office=<OFFICE>`, `?page=`, `?size=` (max 50) | 200 `{"page", "size", "total", "items": [...]}` | 400 bad or unknown parameter, 401, 403 |
| POST | `/api/clearance/<student_id>/<office>/signoff` | staff of that same office only | `{}` (empty JSON object) | 200 updated clearance (same shape as GET) | 400 bad number, office or body, 401, 403 wrong role or office, 404 unknown student, 415 not JSON |
| POST | `/api/clearance/<student_id>/<office>/hold` | staff of that same office only | `{"reason": "<1-200 printable characters>"}` | 200 updated clearance | 400 bad number, office, body or reason, 401, 403, 404, 415 |
| GET | `/api/summary` | admin only | none | 200 `{"students", "cleared", "hold", "holds_by_office": {...}}` | 400 unknown parameter, 401, 403 |
| GET | `/api/imports` | admin only | `?source=LIBRARY\|ACCOUNTING`, `?page=`, `?size=` (max 50) | 200 `{"page", "size", "total", "items": [...]}`, newest first; each item has `batch_id, source, file_name, file_sha256, total_records, accepted_count, rejected_count, imported_at` (never the nonce) | 400, 401, 403 |
| GET | `/api/rejects` | admin only | `?batch_id=<number>`, `?page=`, `?size=` | 200 paged list, newest first; items have `reject_id, batch_id, row_ref, reason, raw_data, logged_at` | 400, 401, 403 |
| GET | `/api/audit` | admin only | `?action=SIGNOFF` (capital letters and _), `?student_id=`, `?office_code=`, `?page=`, `?size=` | 200 paged list, newest first; items have `audit_id, user_id, username, action, student_id, office_code, detail, created_at` | 400, 401, 403 |
| GET | `/api/reports/registrar` | admin only | `?format=csv\|json\|xml` (default `csv`), `?status=HOLD\|CLEARED`, `?masked=true\|false` (default `true`) | 200 attachment download in `text/csv`, `application/json`, or `application/xml` with masked student IDs (`2026-***45`) by default | 400 bad or unknown parameter, 401, 403 |
| GET | `/api/slip/<student_id>` | student (own record only), staff, admin | `?existing=true|false` | 200 `{"student_id", "name", "program_code", "year_level", "overall_status", "issued_at", "expires_at", "short_code", "token", "qr_svg"}` | 400 bad number or query param, 401, 403, 404 unknown student or `NO_ACTIVE_SLIP`, 409 `NOT_CLEARED` if on hold |
| POST | `/api/slip/verify` | staff, admin | `{"token": "<signed slip token>"}` | 200 `{"valid": true\|false, "status": "VALID"\|"REVOKED_HOLD", "short_code", "student_id", "name", "program_code", "year_level", "overall_status", "issued_at", "expires_at", "offices", "message"}` | 400 `INVALID_SLIP` or `SLIP_EXPIRED`, 401, 403, 415 |
| GET | `/api/deadline` | any logged-in user | none (no parameters: a client cannot choose "today") | 200 `{"label", "start_date", "working_days", "deadline_date", "deadline_weekday", "today", "status", "working_days_remaining", "working_days_overdue", "skipped_holidays", "holidays", "note", "warnings"}`; `status` is `NOT_STARTED`, `OPEN`, `DUE_TODAY` or `PAST_DUE`; `holidays` is a sorted list of `{"date": "YYYY-MM-DD", "name": "...", "kind": "..."}` covering every entry in `holidays_ph.json`; `working_days` is computed from the start and deadline dates | 400 any parameter, 401, 503 `CALENDAR_UNAVAILABLE` if a data file is broken |

| PUT | `/api/deadline` | admin only | `{"label": "...", "start_date": "YYYY-MM-DD", "deadline_date": "YYYY-MM-DD"}` (deadline_date must be after start_date, a weekday, and not a Philippine holiday) | 200 `{"status": "updated", "label": "...", "start_date": "...", "deadline_date": "..."}` | 400 invalid date format or deadline_date not after start_date or not a working day, 401, 403, 503 holiday calendar unavailable |

Rules: staff see the reason only for their own office. A student asking for another student's number
or for a number that does not exist gets the same 403.

Write rules (Step 16):
- `<office>` is `LIBRARY`, `ACCOUNTING` or `STUDENT_AFFAIRS` (upper case). Admins and students can never write.
- Check order: student number format (400), office (400), permission (403), body (400/415), student exists (404).
  A wrong-office caller gets 403 even for an unknown student, so existence is never revealed.
- A write is saved as `source = MANUAL` with `updated_by` set to the staff member. Nightly imports never overwrite it.
- Sign-off clears the reason. Staff may sign off over an imported HOLD. Repeating an action is allowed (200).
- Every write is audit-logged (`SIGNOFF` or `HOLD_PLACED`) in the same transaction as the record, with detail
  `<old status> -> <new status>` (`NONE` if the office had no record) plus the reason for holds.
- The response hides other offices' reasons from staff, exactly like `GET /api/clearance/<student_id>`.

## Web pages (Step 17)

| Path | Who | What it is |
|---|---|---|
| `/` | anyone | redirects to `/login` |
| `/login` | anyone | the login form; on success the token is kept in `sessionStorage` and the browser goes to `/home` |
| `/home` | anyone (the page is only a shell) | asks `/api/me`; no valid token sends the visitor back to `/login`; has a logout button. Students, staff and admin each see their own dashboard (all below) |
| `/static/...` | anyone | `css/hub.css`, `js/api.js`, `js/view.js`, `js/login.js`, `js/home.js`, `js/staff.js`, `js/admin.js` |

Page rules:
- Pages contain no student data. Their JavaScript calls `/api`, so the API's permission checks decide what anyone sees.
- Every HTML page carries a Content-Security-Policy (scripts only from this site, no inline scripts, no framing),
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store`.
- Text from the server is always shown with `textContent`, never as HTML.
- Bootstrap 5.3.3 loads from the jsdelivr CDN (the only outside address). For offline use, save the file under
  `app/static/vendor/` and change the link in `app/templates/base.html`.

Student dashboard (Step 18 & Step 23), drawn by `static/js/home.js` from `GET /api/clearance/<own student number>`:
- A large overall badge (`CLEARED`, or `ON HOLD` with a count of holds) and the student's name, number, program and year.
- When `overall_status` is `CLEARED`, `home.js` also fetches `GET /api/slip/<own student number>` and displays the **Official Digital Clearance Slip** card with a scannable QR code (parsed safely via `DOMParser` + `importNode`), short verification code (`DNSC-XXXX-XXXX`), signed verification token, Copy token button, and Print slip button.
- One card per office, in the API's order: the status, the full reason for a hold ("Nothing owed to this office." when cleared),
  and when it was last updated (`Imported ...` for import records, `Updated by office staff ...` for manual ones).
- An office with no record shows "No record on file yet" (Accounting without a record counts as a HOLD, as in `clearance.py`).
- Refresh asks the API again. A 401 (expired session) sends the student back to `/login`.
- Reasons and names are written with `textContent`, so a reason containing HTML is shown as plain text.

Staff dashboard (Step 19 & Step 23), drawn by `static/js/staff.js`. It only calls the API, so every rule is enforced by the API, not the page:
- **Students on hold at my office:** `GET /api/clearance?hold_office=<my office>&page=&size=10`, with Previous / Next and a count. The office
  comes from `/api/me`; the page has no way to choose another office. Each row shows the student, and the reason for MY office in full.
  A student with no Accounting record counts as an Accounting hold, as in `clearance.py`.
- **Look up a student:** a student number box (checked as `2026-12345` before asking) calls `GET /api/clearance/<number>`. Other offices' reasons
  stay masked ("Details are held by the ... office"). Each lookup by staff is audit-logged by the API (`VIEW_CLEARANCE`).
- **Sign off / Place hold:** buttons on the student panel for MY office only. Each opens a confirmation panel first. A hold needs a reason
  (1-200 characters, whitespace tidied). Confirm calls `POST /api/clearance/<number>/<my office>/signoff` or `.../hold`
  (Step 16), shows the returned record, and reloads the list. Sign off is disabled when the office is already CLEARED.
  A blocked or failed call shows the server's message.
- **Verify a clearance slip:** pastes/scans a student's signed slip token into `POST /api/slip/verify` to confirm HMAC authenticity, expiration, and whether the student is still `CLEARED` across all offices.
- Reasons and names are written with `textContent`, so HTML in a reason is shown as plain text.

Admin data (Step 20): all four endpoints above are read-only (a POST gets 405), admin only (staff and students get 403), reject unknown
parameters (400) and use the same paging as `GET /api/clearance`. Filter values are always passed to SQL as `?` parameters, so a filter can
never change a query. The nonce of an import batch is never returned. Reading these lists is not itself audit-logged (it would make the log
grow with every page click); everything that changes data, and every look-up of a student by staff, is.

Admin dashboard (Step 20 & Step 22), drawn by `static/js/admin.js` (read-only, no sign-off or hold buttons):
- Summary tiles from `/api/summary`: students, cleared, on hold, and holds per office.
- Registrar report export card (`GET /api/reports/registrar`): downloads CSV, JSON, or XML files via `fetch` + `Blob` with optional status filter (`CLEARED` / `HOLD`) and student ID masking toggle (masked by default).
- Four tables with the same paging (15 rows per page) and filters: **All students** (`/api/clearance`, filters status and hold office),
  **Import history** (`/api/imports`, filter source), **Rejected records** (`/api/rejects`, filter batch number) and **Audit log**
  (`/api/audit`, filters action, student number, office). A filter the server refuses shows the server's message.
- Every cell is written with `textContent`, so a raw rejected row or audit detail containing HTML is shown as plain text.
- `hub.css` has its own `.d-none` rule, so hidden sections stay hidden even if the Bootstrap CDN cannot be reached.

Clearance deadline (Step 21, R6): Admin sets a start date and deadline date; the deadline date must be a working day (weekday, not holiday). The `working_days_remaining` count is the number of working days from today to the deadline. The rule, the two data files
you edit and where the holiday dates come from are in `docs/clearance_calendar.md`. The same deadline card (date, status badge such as
"9 working days left", "Due today" or "Past due by 2 working days", and the holidays that were skipped) shows at the top of the student,
staff and admin pages, drawn by `HubView.renderDeadline` from `GET /api/deadline`. The badge turns yellow at 3 working days or fewer,
and red on the deadline day and after. If the calendar cannot be read the card is hidden and the rest of the page keeps working.

Registrar reports (Step 22, R10 & R16):
- `GET /api/reports/registrar` generates the official Registrar report in **CSV** (`text/csv`), **JSON** (`application/json`), or **XML** (`application/xml`) with `Content-Disposition: attachment` and `Cache-Control: no-store`.
- Student IDs are masked by default (`2026-12345` becomes `2026-***45`) so reports posted publicly or on bulletin boards comply with R16; admins can also select `masked=false` for internal Registrar reconciliation.
- CSV cells beginning with formula characters (`=`, `+`, `-`, `@`, tab, carriage return) are prefixed with `'` to prevent spreadsheet formula injection, and XML output is built with `xml.etree.ElementTree` so special characters are escaped.
- Every report download is recorded in `audit_log` under action `EXPORT_REPORT` with format, masking, and filter details.

Digital clearance slips (Step 23, R15 & R4):
- `GET /api/slip/<student_id>` issues an HMAC-SHA256 signed slip token (`<base64url_payload>.<hex_sig>`), a short verification code (`DNSC-XXXX-XXXX`), and a server-rendered SVG QR code (`app/qr.py`) for any student whose `overall_status` is `CLEARED` (students on `HOLD` receive `409 NOT_CLEARED`).
- `POST /api/slip/verify` allows office staff and administrators to verify a slip's HMAC signature, expiration window, and current live clearance status in SQLite (detecting if a hold was placed after the slip was issued).
- Both issuance (`ISSUE_SLIP`) and verification (`VERIFY_SLIP`) are recorded in `audit_log`.