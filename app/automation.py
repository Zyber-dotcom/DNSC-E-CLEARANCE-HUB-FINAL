"""Drop-folder automation runner and daily per-office HOLD summary generator (R1 & R2)."""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .clearance import OFFICE_RULES, list_clearances, summarize
from .importers.common import ImporterError
from .importers.pipeline import import_accounting_file, import_library_file
from .manifest import ManifestError, manifest_path_for, verify_file
from .registrar_client import RegistrarClient, RegistrarError
from .students import sync_students


def _utc_stamp(now=None):
    dt = now or datetime.now(timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _date_tag(now=None):
    dt = now or datetime.now().astimezone()
    return dt.strftime("%Y-%m-%d")


def _archive_destination(archive_dir, filename, now=None):
    """Return a non-overwriting destination Path inside archive_dir."""
    dest = archive_dir / filename
    if not dest.exists():
        return dest
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    return archive_dir / f"{dest.stem}_{stamp}{dest.suffix}"


def _move_to_archive(file_path, archive_dir, now=None):
    """Move a processed export file and its .manifest.json sidecar into archive_dir."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived_data = _archive_destination(archive_dir, file_path.name, now=now)
    shutil.move(str(file_path), str(archived_data))

    sidecar = manifest_path_for(file_path)
    archived_manifest = None
    if sidecar.is_file():
        archived_manifest = archive_dir / f"{archived_data.name}.manifest.json"
        shutil.move(str(sidecar), str(archived_manifest))
    return archived_data, archived_manifest


def _discover_drop_files(drop_dir):
    """Return sorted candidate export files in drop_dir (ignoring manifests and hidden files)."""
    if not drop_dir.is_dir():
        return []
    files = []
    for entry in sorted(drop_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_file():
            continue
        if entry.name.startswith(".") or entry.name.endswith(".manifest.json"):
            continue
        files.append(entry)
    return files


def generate_daily_hold_summary(conn, logs_dir, now=None):
    """Build and write the daily 'students on HOLD' summary per office (R2).

    Writes both a human-readable text report and a structured JSON summary into logs_dir.
    """
    logs_dir = Path(logs_dir)
    logs_dir.mkdir(parents=True, exist_ok=True)
    date_tag = _date_tag(now)
    generated_at = _utc_stamp(now)

    office_names = {r["office_code"]: r["office_name"] for r in conn.execute("SELECT office_code, office_name FROM offices")}
    all_clearances = list_clearances(conn)
    counts = summarize(all_clearances)

    offices_report = []
    lines = [
        f"DNSC e-Clearance Hub - Daily Students on HOLD Summary ({date_tag})",
        f"Generated at: {generated_at}",
        f"Total students: {counts['students']} | Overall CLEARED: {counts['cleared']} | Overall ON HOLD: {counts['hold']}",
        "=" * 76,
    ]

    for code, _, _ in OFFICE_RULES:
        label = office_names.get(code, code)
        held_students = []
        for student in all_clearances:
            hold_entry = next((h for h in student["holds"] if h["office_code"] == code), None)
            if hold_entry is not None:
                held_students.append({
                    "student_id": student["student_id"],
                    "name": student["name"],
                    "program_code": student["program_code"],
                    "year_level": student["year_level"],
                    "reason": hold_entry["reason"] or "On hold",
                })

        offices_report.append({
            "office_code": code,
            "office_name": label,
            "hold_count": len(held_students),
            "students": held_students,
        })

        lines.append("")
        lines.append(f"[{label} ({code})] - {len(held_students)} student(s) on HOLD")
        lines.append("-" * 76)
        if not held_students:
            lines.append("  None.")
        else:
            for item in held_students:
                lines.append(
                    f"  - {item['student_id']} | {item['name']} ({item['program_code']}-{item['year_level']}) | {item['reason']}"
                )

    text_path = logs_dir / f"daily_hold_summary_{date_tag}.txt"
    json_path = logs_dir / f"daily_hold_summary_{date_tag}.json"
    text_body = "\n".join(lines) + "\n"
    json_payload = {
        "report": "DNSC e-Clearance Hub - Daily Students on HOLD Summary",
        "date": date_tag,
        "generated_at": generated_at,
        "summary": counts,
        "offices": offices_report,
    }

    text_path.write_text(text_body, encoding="utf-8")
    json_path.write_text(json.dumps(json_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "date": date_tag,
        "generated_at": generated_at,
        "summary": counts,
        "offices": offices_report,
        "text_path": text_path,
        "json_path": json_path,
    }


def run_drop_folder(
    conn,
    hmac_key,
    drop_dir,
    archive_dir,
    logs_dir,
    sync_registrar=False,
    registrar_client=None,
    now=None,
):
    """Process all files in drop_dir, archive successful ones, log results, and write the daily HOLD summary (R1 & R2)."""
    drop_dir = Path(drop_dir)
    archive_dir = Path(archive_dir)
    logs_dir = Path(logs_dir)
    drop_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    run_dt = now or datetime.now().astimezone()
    date_tag = _date_tag(run_dt)
    log_path = logs_dir / f"automation_{date_tag}.log"
    log_lines = []

    def record(level, message):
        entry = f"[{_utc_stamp()}] [{level}] {message}"
        log_lines.append(entry)

    record("INFO", f"Automation run started (drop_dir={drop_dir.name}, archive_dir={archive_dir.name})")

    registrar_result = None
    if sync_registrar:
        try:
            client = registrar_client or RegistrarClient()
            students = client.fetch_all_students()
            registrar_result = sync_students(conn, students)
            record(
                "INFO",
                f"Registrar sync succeeded: total={registrar_result['total']}, "
                f"inserted={registrar_result['inserted']}, updated={registrar_result['updated']}",
            )
        except RegistrarError as error:
            record("ERROR", f"Registrar sync failed: {error}")
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write("\n".join(log_lines) + "\n")
            raise

    candidates = _discover_drop_files(drop_dir)
    if not candidates:
        record("INFO", "No drop-folder export files found to process.")

    processed = []
    failed = []

    for file_path in candidates:
        try:
            manifest = verify_file(file_path, hmac_key, conn)
            source = manifest["source"]
            if source == "library":
                summary = import_library_file(file_path, hmac_key, conn)
            elif source == "accounting":
                summary = import_accounting_file(file_path, hmac_key, conn)
            else:
                raise ImporterError("WRONG_SOURCE", f"Unsupported manifest source '{source}'")

            archived_file, _ = _move_to_archive(file_path, archive_dir, now=run_dt)
            item = {
                "file": file_path.name,
                "archived_as": archived_file.name,
                "source": source,
                "batch_id": summary["batch_id"],
                "total": summary["total"],
                "accepted": summary["accepted"],
                "rejected": summary["rejected"],
                "failsafe_holds": summary["failsafe_holds"],
                "skipped_manual": summary["skipped_manual"],
            }
            processed.append(item)
            record(
                "INFO",
                f"Imported and archived {file_path.name} -> {archived_file.name} "
                f"(source={source}, batch=#{summary['batch_id']}, accepted={summary['accepted']}/{summary['total']}, "
                f"rejected={summary['rejected']}, failsafe_holds={summary['failsafe_holds']})",
            )
        except (ManifestError, ImporterError) as error:
            failed.append({"file": file_path.name, "code": error.code, "message": str(error)})
            record("ERROR", f"Rejected {file_path.name} [{error.code}]: {error} (left in drop_folder)")

    hold_summary = generate_daily_hold_summary(conn, logs_dir, now=run_dt)
    record(
        "INFO",
        f"Daily HOLD summary written to {hold_summary['text_path'].name} "
        f"(students={hold_summary['summary']['students']}, cleared={hold_summary['summary']['cleared']}, "
        f"hold={hold_summary['summary']['hold']})",
    )
    record("INFO", f"Automation run finished: imported={len(processed)}, failed={len(failed)}")

    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(log_lines) + "\n")

    return {
        "log_path": log_path,
        "registrar": registrar_result,
        "processed": processed,
        "failed": failed,
        "hold_summary": hold_summary,
    }