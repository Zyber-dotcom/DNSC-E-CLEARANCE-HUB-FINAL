"""The full import pipeline: verify the file, parse it, check it, then save it."""
from ..manifest import verify_and_read
from .accounting import parse_accounting_csv
from .common import ImporterError
from .failsafe import build_failsafe_holds
from .library import parse_library_xml
from .store import save_import


def _registrar_ids(conn):
    return {row["student_id"] for row in conn.execute("SELECT student_id FROM students")}


def _import_file(file_path, key, conn, source, parse, office_code, office_label, student_key):
    """Shared steps for every source. Returns a summary dict, or raises ManifestError / ImporterError."""
    manifest, data = verify_and_read(file_path, key, conn)   # 1. nothing is read before this passes

    if manifest["source"] != source:                         # 2. right kind of file for this importer?
        raise ImporterError("WRONG_SOURCE", f"Manifest says source='{manifest['source']}', expected '{source}'")

    registrar_ids = _registrar_ids(conn)
    if not registrar_ids:
        raise ImporterError("NO_STUDENTS", "No students in the database. Run sync_registrar.py first")

    result = parse(data, registrar_ids)                      # 3. parse and validate every record

    if result["total"] != manifest["record_count"]:          # 4. did we get the whole file, no more, no less?
        raise ImporterError("COUNT_MISMATCH",
                            f"Manifest promises {manifest['record_count']} records but the file has {result['total']}")

    # 5. fail-safe: a rejected record for a real student must never look like a free pass
    result["failsafe_holds"] = build_failsafe_holds(result, registrar_ids, office_code, office_label, student_key)

    return save_import(conn, manifest, result)               # 6. save everything, or nothing


def import_library_file(file_path, key, conn):
    return _import_file(file_path, key, conn, "library", parse_library_xml, "LIBRARY", "Library", "studentNo")


def import_accounting_file(file_path, key, conn):
    return _import_file(file_path, key, conn, "accounting", parse_accounting_csv, "ACCOUNTING", "Accounting", "StudentNo")