"""Scheduled automation entrypoint for the DNSC e-Clearance Hub (R1 & R2).

Processes signed files in drop_folder/, writes timestamped logs to logs/, archives processed
files to archive/, and produces a daily per-office 'students on HOLD' summary.

Usage:
  python run_automation.py
  python run_automation.py --sync-registrar
"""
import argparse
import sys
from pathlib import Path

from app import config, db
from app.automation import run_drop_folder
from app.registrar_client import RegistrarError


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run DNSC e-Clearance Hub drop-folder automation (R1 & R2).")
    parser.add_argument(
        "--sync-registrar",
        action="store_true",
        help="Pull the latest student masterlist from the Registrar API before importing drop files.",
    )
    parser.add_argument("--drop-dir", type=Path, default=config.BASE_DIR / "drop_folder")
    parser.add_argument("--archive-dir", type=Path, default=config.BASE_DIR / "archive")
    parser.add_argument("--logs-dir", type=Path, default=config.BASE_DIR / "logs")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    db.init_db()
    conn = db.get_connection()
    try:
        result = run_drop_folder(
            conn=conn,
            hmac_key=config.HUB_HMAC_KEY,
            drop_dir=args.drop_dir,
            archive_dir=args.archive_dir,
            logs_dir=args.logs_dir,
            sync_registrar=args.sync_registrar,
        )
    except RegistrarError as error:
        print(f"Automation aborted: Registrar sync failed: {error}", file=sys.stderr)
        return 1
    finally:
        conn.close()

    print(f"Automation log     : {result['log_path']}")
    print(f"Files imported     : {len(result['processed'])}")
    for item in result["processed"]:
        print(
            f"  [OK] {item['file']} -> archive/{item['archived_as']} "
            f"(batch #{item['batch_id']}, accepted {item['accepted']}/{item['total']}, rejected {item['rejected']})"
        )
    if result["failed"]:
        print(f"Files rejected     : {len(result['failed'])}")
        for item in result["failed"]:
            print(f"  [ERR] {item['file']} [{item['code']}]: {item['message']}")

    summary = result["hold_summary"]["summary"]
    print(f"Daily HOLD summary : {result['hold_summary']['text_path']}")
    print(
        f"  Students={summary['students']}, Cleared={summary['cleared']}, On HOLD={summary['hold']} "
        f"(Library={summary['holds_by_office']['LIBRARY']}, "
        f"Accounting={summary['holds_by_office']['ACCOUNTING']}, "
        f"Student Affairs={summary['holds_by_office']['STUDENT_AFFAIRS']})"
    )
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())