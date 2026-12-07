"""Fail-safe: a record we cannot process must never turn into a free pass."""


def _student_from_reject(rejected, key):
    """Find the student number inside a rejected record (None if there is no usable one)."""
    raw = rejected.get("raw", {})
    candidate = raw.get(key)
    if candidate is None and isinstance(raw.get("fields"), list) and raw["fields"]:
        candidate = raw["fields"][0]          # a row with the wrong number of fields: try its first cell
    return candidate.strip() if isinstance(candidate, str) else None


def build_failsafe_holds(result, registrar_ids, office_code, office_label, key):
    """Make a HOLD for every student whose record was rejected and who has NO accepted record in this file.

    Without this, a data error would silently show the student as CLEARED for this office.
    Only students that really exist in the Registrar masterlist get a HOLD.
    """
    accepted_ids = {item["student_id"] for item in result["accepted"]}
    holds = []
    done = set()
    for rejected in result["rejects"]:
        student_id = _student_from_reject(rejected, key)
        if student_id and student_id in registrar_ids and student_id not in accepted_ids and student_id not in done:
            holds.append({
                "student_id": student_id,
                "office_code": office_code,
                "status": "HOLD",
                "reason": f"{office_label} record could not be processed - please see the {office_label} office",
                "source_ref": rejected["row_ref"],
            })
            done.add(student_id)
    return holds