"""Pulls the official student list from the Registrar API and saves it in the Hub database."""
import sys

from app import config, db
from app.registrar_client import RegistrarClient, RegistrarError
from app.students import sync_students

db.init_db()

try:
    students = RegistrarClient().fetch_all_students()
except RegistrarError as error:
    print(f"Sync FAILED: {error}")
    sys.exit(1)

conn = db.get_connection()
try:
    result = sync_students(conn, students)
    by_status = conn.execute(
        "SELECT reg_status, COUNT(*) AS n FROM students GROUP BY reg_status ORDER BY reg_status"
    ).fetchall()
    by_program = conn.execute(
        "SELECT program_code, COUNT(*) AS n FROM students GROUP BY program_code ORDER BY program_code"
    ).fetchall()
finally:
    conn.close()

print(f"Fetched {result['total']} students from the Registrar.")
print(f"Saved: {result['inserted']} new, {result['updated']} updated.")
print("By status :", ", ".join(f"{r['reg_status']}={r['n']}" for r in by_status))
print("By program:", ", ".join(f"{r['program_code']}={r['n']}" for r in by_program))
print(f"Database: {config.DATABASE_PATH}")