# Mapping specification: Library XML to common clearance schema

Source: `library_export_YYYY-MM-DD.xml` (XML, nightly file). Office code in the Hub: `LIBRARY`.
Each `<borrower>` becomes one clearance item, or one reject-log entry with every reason found.

| Source field | Target (common schema) | Rule | Reject condition (code) |
|---|---|---|---|
| `borrower@card` | `source_ref` | Kept as is | Not `LIB-` plus 4 digits (`BAD_CARD`) |
| `studentNo` | `student_id` | Trimmed text | Not `####-#####` (`BAD_STUDENT_ID`); not in the Registrar masterlist (`NOT_IN_REGISTRAR`); a record for this student was already accepted (`DUPLICATE_STUDENT`) |
| `name` | validated only | Must look like `LAST, First M.` | `BAD_NAME` |
| `program` | validated only | BSA, BSED-MATH, BSCRIM, BSIT or BSIS | `UNKNOWN_PROGRAM` |
| `yearLevel` | validated only | Whole number 1 to 6 | `BAD_YEAR` |
| `email` | validated only | Must look like an email address | `BAD_EMAIL` |
| `lastBorrowed` | validated only | Real date in `MM/DD/YYYY` | `BAD_DATE` |
| `unreturnedBooks` | `status`, `reason` | Whole number; more than 0 gives HOLD with "N unreturned book(s)" | `BAD_COUNT` |
| `unpaidFines` | `status`, `reason` | Amount with up to 2 decimals; more than 0 gives HOLD with "unpaid library fine of PHP X.XX" | `BAD_FINE`; negative (`NEGATIVE_FINE`) |
| (none) | `office_code` | Always `LIBRARY` | n/a |
| (derived) | `status` | HOLD if any hold reason exists, otherwise CLEARED | n/a |

Unknown extra elements inside a borrower are rejected (`UNEXPECTED_FIELD`); missing or empty fields are rejected (`MISSING_FIELD`).

Whole-file rejections: file over 5 MB (`FILE_TOO_LARGE`); DOCTYPE or ENTITY present (`XML_FORBIDDEN`); not well-formed XML or wrong root element (`XML_INVALID`).

Fail-safe: when a record is rejected but its student number belongs to a student in the Registrar masterlist,
and no other record for that student was accepted from the same file, the Hub saves a HOLD for that office
with the reason "<Office> record could not be processed - please see the <Office> office". A rejected record
therefore can never make a student appear CLEARED. A corrected file replaces the HOLD with the real status.
Records set by office staff are never overwritten. Rejected records for numbers that are not in the masterlist
are only logged.