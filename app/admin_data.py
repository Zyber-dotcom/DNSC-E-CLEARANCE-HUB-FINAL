"""Read-only queries for the admin pages: import history, rejected records, audit log (R12, R16).

Every query is a fixed piece of SQL. The only parts that vary are the filter VALUES, and those are always
passed as ? parameters, never pasted into the SQL text, so a filter can never change what the query does.
"""


def _page(conn, select, table, where, params, order, page, size):
    """Run one filtered, newest-first page. Returns (total matching rows, list of dicts)."""
    total = conn.execute(f"SELECT COUNT(*) FROM {table} {where}", params).fetchone()[0]
    rows = conn.execute(f"SELECT {select} FROM {table} {where} ORDER BY {order} LIMIT ? OFFSET ?",
                        [*params, size, (page - 1) * size]).fetchall()
    return total, [dict(row) for row in rows]


def list_imports(conn, source=None, page=1, size=20):
    """Import history, newest first. The one-time nonce is never returned (it is a replay-protection secret)."""
    where, params = ("WHERE source = ?", [source]) if source else ("", [])
    return _page(conn,
                 "batch_id, source, file_name, file_sha256, total_records, accepted_count, rejected_count, imported_at",
                 "import_batches", where, params, "batch_id DESC", page, size)


def list_rejects(conn, batch_id=None, page=1, size=20):
    """Records that an importer refused, newest first, with the reason and the raw row."""
    where, params = ("WHERE batch_id = ?", [batch_id]) if batch_id is not None else ("", [])
    return _page(conn, "reject_id, batch_id, row_ref, reason, raw_data, logged_at",
                 "reject_log", where, params, "reject_id DESC", page, size)


def list_audit(conn, action=None, student_id=None, office_code=None, page=1, size=20):
    """The audit log, newest first, with the username of whoever acted (empty for a failed login by an unknown name)."""
    clauses, params = [], []
    for column, value in (("a.action", action), ("a.student_id", student_id), ("a.office_code", office_code)):
        if value is not None:
            clauses.append(f"{column} = ?")
            params.append(value)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    total = conn.execute(f"SELECT COUNT(*) FROM audit_log a {where}", params).fetchone()[0]
    rows = conn.execute(
        "SELECT a.audit_id, a.user_id, u.username, a.action, a.student_id, a.office_code, a.detail, a.created_at "
        f"FROM audit_log a LEFT JOIN users u ON u.user_id = a.user_id {where} "
        "ORDER BY a.audit_id DESC LIMIT ? OFFSET ?", [*params, size, (page - 1) * size]).fetchall()
    return total, [dict(row) for row in rows]