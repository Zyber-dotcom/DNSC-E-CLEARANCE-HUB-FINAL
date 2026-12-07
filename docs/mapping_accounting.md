# Mapping specification: Accounting CSV to common clearance schema

Source: `accounting_balances_YYYY-MM-DD.csv` (CSV, daily file, UTF-8, header on line 1).
Office code in the Hub: `ACCOUNTING`. Each data row becomes one clearance item, or one reject-log
entry with every reason found. The header must be exactly:
`StudentNo,Name,Term,Assessed,Paid,Balance,LastPaymentDate`.

| Source field | Target (common schema) | Rule | Reject condition (code) |
|---|---|---|---|
| (line number) | `source_ref` | `line N` | n/a |
| `StudentNo` | `student_id` | Trimmed text | Not `####-#####` (`BAD_STUDENT_ID`); not in the Registrar masterlist (`NOT_IN_REGISTRAR`); a row for this student was already accepted (`DUPLICATE_STUDENT`) |
| `Name` | validated only | Must look like `Last, First` | `BAD_NAME` |
| `Term` | validated only | `1S`, `2S` or `SS`, then `YYYY-YYYY` | `BAD_TERM` |
| `Assessed` | validated only | Amount, optional thousands commas, up to 2 decimals | `BAD_AMOUNT`; negative (`NEGATIVE_AMOUNT`) |
| `Paid` | validated only | Same as Assessed | `BAD_AMOUNT`; negative (`NEGATIVE_AMOUNT`) |
| `Balance` | `status`, `reason` | Same as Assessed. More than 0 gives HOLD with "unpaid balance of PHP X,XXX.XX"; exactly 0 gives CLEARED | `BAD_AMOUNT`; negative (`NEGATIVE_AMOUNT`) |
| (Assessed, Paid, Balance) | consistency check | Assessed minus Paid must equal Balance | `BALANCE_MISMATCH` |
| `LastPaymentDate` | validated only | Real `YYYY-MM-DD` date. May be empty only if Paid is 0. Dates after the export date are accepted | `BAD_DATE`; empty while Paid is above 0 (`MISSING_PAYMENT_DATE`) |
| (none) | `office_code` | Always `ACCOUNTING` | n/a |

Any other field left empty is rejected (`MISSING_FIELD`); a row without exactly 7 fields is rejected (`BAD_ROW_SHAPE`).

Whole-file rejections: over 5 MB (`FILE_TOO_LARGE`); not UTF-8 or contains binary data (`CSV_INVALID`);
wrong or reordered header (`BAD_HEADER`). Blank lines are ignored.

Fail-safe: when a record is rejected but its student number belongs to a student in the Registrar masterlist,
and no other record for that student was accepted from the same file, the Hub saves a HOLD for that office
with the reason "<Office> record could not be processed - please see the <Office> office". A rejected record
therefore can never make a student appear CLEARED. A corrected file replaces the HOLD with the real status.
Records set by office staff are never overwritten. Rejected records for numbers that are not in the masterlist
are only logged.