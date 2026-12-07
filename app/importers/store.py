"""Saving import results to the database (shared by the Library and Accounting importers)."""
import json
import sqlite3

from ..manifest import ManifestError
from ..students import utc_now

# Insert a new clearance record, or refresh an existing one - but ONLY if it came from an
# earlier import. Records entered by office staff (source = 'MANUAL') are never overwritten.
UPSERT_CLEARANCE = """
INSERT INTO clearance_records (student_id, office_code, status, reason, source, updated_at, updated_by)
VALUES (?, ?, ?, ?, 'IMPORT', ?, NULL)
ON CONFLICT (student_id, office_code) DO UPDATE SET
    status     = excluded.status,
    reason     = excluded.reason,
    source     = 'IMPORT',
    updated_at = excluded.updated_at,
    updated_by = NULL
WHERE clearance_records.source = 'IMPORT'
"""


def save_import(conn, manifest, result, now=None):
    """Save one verified, parsed file. All-or-nothing: if anything fails, nothing is saved.

    Writes the batch (which records the one-time nonce), the clearance records, and the reject log.
    Fail-safe HOLDs (students whose record could not be processed) are saved like normal records.
    """
    now = now or utc_now()
    failsafe_holds = result.get("failsafe_holds", [])
    skipped_manual = 0

    with conn:  # one transaction: commit at the end, or roll everything back on any error
        try:
            cursor = conn.execute(
                "INSERT INTO import_batches (source, file_name, file_sha256, nonce, total_records, "
                "accepted_count, rejected_count, imported_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (manifest["source"].upper(), manifest["file"], manifest["sha256"], manifest["nonce"],
                 result["total"], len(result["accepted"]), len(result["rejects"]), now))
        except sqlite3.IntegrityError as error:
            if "import_batches.nonce" in str(error):  # the database itself refuses a reused nonce
                raise ManifestError("REPLAY", "This file was already imported (nonce reused)") from None
            raise
        batch_id = cursor.lastrowid

        for item in result["accepted"] + failsafe_holds:
            outcome = conn.execute(UPSERT_CLEARANCE, (
                item["student_id"], item["office_code"], item["status"], item["reason"], now))
            if outcome.rowcount == 0:  # an existing MANUAL record was left untouched
                skipped_manual += 1

        for rejected in result["rejects"]:
            conn.execute(
                "INSERT INTO reject_log (batch_id, row_ref, reason, raw_data, logged_at) VALUES (?, ?, ?, ?, ?)",
                (batch_id, rejected["row_ref"],
                 "; ".join(f"{r['code']}: {r['message']}" for r in rejected["reasons"]),
                 json.dumps(rejected["raw"], ensure_ascii=False), now))

    holds = sum(1 for item in result["accepted"] if item["status"] == "HOLD")
    return {"batch_id": batch_id, "total": result["total"], "accepted": len(result["accepted"]),
            "rejected": len(result["rejects"]), "holds": holds,
            "cleared": len(result["accepted"]) - holds, "failsafe_holds": len(failsafe_holds),
            "skipped_manual": skipped_manual}