"""Automation runner & daily HOLD summary tests (Step 24, R1 & R2). Run with:  python -m tests.test_automation"""
import json
import logging
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app import db
from app.automation import run_drop_folder
from app.manifest import build_manifest, manifest_path_for
from app.students import sync_students

logging.disable(logging.CRITICAL)

results = []
ROOT = Path(__file__).resolve().parent.parent
STARTER = ROOT / "starter_kit"
TEST_HMAC_KEY = "automation-test-hmac-key-2026"


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def load_starter_students():
    raw = json.loads((STARTER / "registrar_students.json").read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw
    for key in ("students", "items", "data"):
        if isinstance(raw.get(key), list):
            return raw[key]
    raise ValueError("Could not find student list inside registrar_students.json")


def write_signed_export(drop_dir, filename, source, content, record_count, key=TEST_HMAC_KEY):
    file_path = drop_dir / filename
    file_path.write_text(content, encoding="utf-8")
    manifest = build_manifest(file_path, source, record_count, key)
    manifest_path_for(file_path).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return file_path


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    tmp_path = Path(tmp)
    db_path = tmp_path / "auto.db"
    drop_dir = tmp_path / "drop_folder"
    archive_dir = tmp_path / "archive"
    logs_dir = tmp_path / "logs"
    drop_dir.mkdir()

    db.init_db(db_path)
    conn = db.get_connection(db_path)

    # Load the 40 starter-kit students so the starter Library XML & Accounting CSV match real IDs
    sync_students(conn, load_starter_students())

    # Copy starter XML + CSV into temp drop_folder and sign them with TEST_HMAC_KEY
    xml_src = (STARTER / "drop_folder" / "library_export_2026-11-20.xml").read_text(encoding="utf-8")
    csv_src = (STARTER / "drop_folder" / "accounting_balances_2026-11-20.csv").read_text(encoding="utf-8")
    xml_file = write_signed_export(drop_dir, "library_export_2026-11-20.xml", "library", xml_src, 29)
    csv_file = write_signed_export(drop_dir, "accounting_balances_2026-11-20.csv", "accounting", csv_src, 42)

    # Also place a tampered accounting file that must be rejected and NOT archived
    tampered_content = (STARTER / "tamper_tests" / "accounting_balances_2026-11-20.csv").read_text(encoding="utf-8")
    tampered_file = drop_dir / "tampered_accounting_2026-11-21.csv"
    tampered_file.write_text(tampered_content, encoding="utf-8")
    shutil.copy2(
        STARTER / "tamper_tests" / "accounting_balances_2026-11-20.csv.manifest.json",
        manifest_path_for(tampered_file),
    )

    fixed_now = datetime(2026, 11, 25, 14, 30, tzinfo=timezone.utc)
    outcome = run_drop_folder(
        conn=conn,
        hmac_key=TEST_HMAC_KEY,
        drop_dir=drop_dir,
        archive_dir=archive_dir,
        logs_dir=logs_dir,
        now=fixed_now,
    )

    # --- R1: valid files imported & moved to archive/, invalid file left in drop_folder/ -------
    check("automation: imports the 2 valid files and flags the 1 tampered file",
          len(outcome["processed"]) == 2 and len(outcome["failed"]) == 1)
    check("automation: moves imported XML and CSV plus their manifests to archive/",
          not xml_file.exists()
          and not manifest_path_for(xml_file).exists()
          and not csv_file.exists()
          and not manifest_path_for(csv_file).exists()
          and (archive_dir / "library_export_2026-11-20.xml").is_file()
          and (archive_dir / "library_export_2026-11-20.xml.manifest.json").is_file()
          and (archive_dir / "accounting_balances_2026-11-20.csv").is_file()
          and (archive_dir / "accounting_balances_2026-11-20.csv.manifest.json").is_file())
    check("automation: leaves tampered file in drop_folder/ and never archives it",
          tampered_file.is_file() and not (archive_dir / tampered_file.name).exists())

    # --- R1: timestamped log written --------------------------------------------------------
    log_text = outcome["log_path"].read_text(encoding="utf-8")
    check("automation: writes timestamped log with imported and rejected entries",
          outcome["log_path"].name == "automation_2026-11-25.log"
          and "[INFO] Imported and archived library_export_2026-11-20.xml" in log_text
          and "[INFO] Imported and archived accounting_balances_2026-11-20.csv" in log_text
          and "[ERROR] Rejected tampered_accounting_2026-11-21.csv" in log_text)

    # --- R2: daily per-office HOLD summary written in TXT and JSON --------------------------
    hold_summary = outcome["hold_summary"]
    txt_report = hold_summary["text_path"].read_text(encoding="utf-8")
    json_report = json.loads(hold_summary["json_path"].read_text(encoding="utf-8"))
    check("automation: writes daily HOLD summary files (.txt and .json) for all 3 offices",
          hold_summary["text_path"].name == "daily_hold_summary_2026-11-25.txt"
          and hold_summary["json_path"].name == "daily_hold_summary_2026-11-25.json"
          and "[Library (LIBRARY)]" in txt_report
          and "[Accounting / Cashier (ACCOUNTING)]" in txt_report
          and "[Student Affairs (STUDENT_AFFAIRS)]" in txt_report
          and [o["office_code"] for o in json_report["offices"]] == ["LIBRARY", "ACCOUNTING", "STUDENT_AFFAIRS"])
    check("automation: daily HOLD summary counts match live clearance state",
          json_report["summary"]["students"] == 40
          and json_report["summary"]["hold"] > 0
          and json_report["offices"][0]["hold_count"] > 0
          and json_report["offices"][1]["hold_count"] > 0)

    # --- R1: running again when drop_folder only has the rejected file is idempotent ----------
    tampered_file.unlink()
    manifest_path_for(tampered_file).unlink()
    second_run = run_drop_folder(
        conn=conn,
        hmac_key=TEST_HMAC_KEY,
        drop_dir=drop_dir,
        archive_dir=archive_dir,
        logs_dir=logs_dir,
        now=fixed_now,
    )
    check("automation: second run on empty drop_folder succeeds cleanly with 0 failures",
          len(second_run["processed"]) == 0 and len(second_run["failed"]) == 0)

    conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)