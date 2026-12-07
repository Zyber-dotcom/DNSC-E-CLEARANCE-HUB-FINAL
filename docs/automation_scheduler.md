# Automated Drop-Folder Processing & Daily HOLD Summary (R1 & R2)

`run_automation.py` automates nightly clearance imports and generates the daily per-office **Students on HOLD** summary.

## What `run_automation.py` Does

1. *(Optional `--sync-registrar`)* Fetches the latest official student masterlist from the Registrar API (`R5`).
2. Scans `drop_folder/` for export files (`.xml` and `.csv`, ignoring `.manifest.json` sidecar files).
3. Verifies each file's HMAC-SHA256 signature, SHA-256 hash, filename, and one-time nonce (`R14`) before reading any records.
4. Maps and imports valid Library XML and Accounting CSV records into SQLite (`R9`), recording invalid rows in `reject_log` and applying fail-safe holds where needed.
5. Moves each successfully imported export file **and** its `.manifest.json` sidecar into `archive/` (`R1`). Any tampered, unsigned, or replayed file stays in `drop_folder/` and is logged as an error.
6. Appends timestamped entries to `logs/automation_YYYY-MM-DD.log` (`R1`).
7. Writes the daily per-office **Students on HOLD** summary to `logs/daily_hold_summary_YYYY-MM-DD.txt` and `logs/daily_hold_summary_YYYY-MM-DD.json` (`R2`).

## Manual Run

From the project root:

```bash
python run_automation.py