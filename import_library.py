"""Imports the Library export: verify, parse, and SAVE to the database.

Usage:  python import_library.py [path-to-library-xml]
"""
import sys
from pathlib import Path

from app import config, db
from app.importers.common import ImporterError
from app.importers.pipeline import import_library_file
from app.manifest import ManifestError

path = Path(sys.argv[1]) if len(sys.argv) > 1 else config.BASE_DIR / "drop_folder" / "library_export_2026-11-20.xml"

db.init_db()
conn = db.get_connection()
try:
    summary = import_library_file(path, config.HUB_HMAC_KEY, conn)
except ManifestError as error:
    sys.exit(f"REJECTED [{error.code}] {path.name}: {error}")
except ImporterError as error:
    sys.exit(f"IMPORT FAILED [{error.code}] {path.name}: {error}")
finally:
    conn.close()

print(f"Imported {path.name} as batch #{summary['batch_id']}")
print(f"  Records in file : {summary['total']}")
print(f"  Accepted        : {summary['accepted']}  (HOLD {summary['holds']}, CLEARED {summary['cleared']})")
print(f"  Rejected        : {summary['rejected']}  (see the reject_log table)")
if summary["skipped_manual"]:
    print(f"  Left untouched  : {summary['skipped_manual']} record(s) set by office staff")

if summary["failsafe_holds"]:
    print(f"  Held for staff check : {summary['failsafe_holds']} student(s) whose record could not be processed")