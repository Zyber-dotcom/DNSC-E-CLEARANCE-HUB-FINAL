"""Dry run of the Library import: verifies, parses and reports. Saves NOTHING.

Usage:  python library_dryrun.py [path-to-library-xml]
"""
import sys
from pathlib import Path

from app import config, db
from app.importers.common import ImporterError
from app.importers.library import parse_library_xml
from app.manifest import ManifestError, verify_file

path = Path(sys.argv[1]) if len(sys.argv) > 1 else config.BASE_DIR / "drop_folder" / "library_export_2026-11-20.xml"

conn = db.get_connection()
try:
    db.init_db()
    try:
        verify_file(path, config.HUB_HMAC_KEY, conn)   # first: never read a file that is not verified
    except ManifestError as error:
        sys.exit(f"REJECTED [{error.code}] {path.name}: {error}")
    registrar_ids = {row["student_id"] for row in conn.execute("SELECT student_id FROM students")}
finally:
    conn.close()

if not registrar_ids:
    sys.exit("No students in the database. Run: python sync_registrar.py")

try:
    result = parse_library_xml(path.read_bytes(), registrar_ids)
except ImporterError as error:
    sys.exit(f"FILE REJECTED [{error.code}]: {error}")

holds = [item for item in result["accepted"] if item["status"] == "HOLD"]
print(f"Manifest verified. {result['total']} records in {path.name}")
print(f"Accepted: {len(result['accepted'])}  (HOLD: {len(holds)}, CLEARED: {len(result['accepted']) - len(holds)})")
print(f"Rejected: {len(result['rejects'])}")

print("\nREJECTED RECORDS")
for rejected in result["rejects"]:
    print(f"  {rejected['row_ref']}")
    for item in rejected["reasons"]:
        print(f"      {item['code']}: {item['message']}")

print("\nLIBRARY HOLDS")
for item in holds:
    print(f"  {item['student_id']}  {item['source_ref']}  {item['reason']}")
print("\nDry run only: nothing was saved.")