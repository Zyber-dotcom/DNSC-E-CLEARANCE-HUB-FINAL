"""Password and user tests. Run from the project root with:  python -m tests.test_security"""
import sqlite3
import sys
import tempfile
from pathlib import Path

from app import db
from app.security import hash_password, verify_password
from app.users import create_user, find_user

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def raises(error_type, func, *args):
    """True if calling func(*args) raises the given error type."""
    try:
        func(*args)
    except error_type:
        return True
    return False


PASSWORD = "Str0ng-Pass!"

hashed = hash_password(PASSWORD)
check("hash is different from the password", hashed != PASSWORD)
check("hash uses pbkdf2:sha256", hashed.startswith("pbkdf2:sha256"))
check("correct password verifies", verify_password(PASSWORD, hashed))
check("wrong password is rejected", not verify_password("wrong-password", hashed))
check("same password gives different hashes (salt)", hash_password(PASSWORD) != hashed)
check("password shorter than 8 characters is rejected", raises(ValueError, hash_password, "short"))

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "test.db"
    db.init_db(path)
    conn = db.get_connection(path)
    try:
        create_user(conn, "admin_one", PASSWORD, "admin")
        row = find_user(conn, "admin_one")
        check("create_user stores a hash, not the password",
              row is not None and row["password_hash"] != PASSWORD
              and verify_password(PASSWORD, row["password_hash"]))
        check("find_user returns the new user", row is not None and row["role"] == "admin")
        check("unknown role is rejected", raises(ValueError, create_user, conn, "user_two", PASSWORD, "superuser"))
        check("username with SQL characters is rejected by the allow-list",
              raises(ValueError, create_user, conn, "x'; DROP TABLE users;--", PASSWORD, "admin"))

        injection = find_user(conn, "' OR '1'='1")
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        check("SQL injection string finds nothing and the table is intact", injection is None and count == 1)

        check("duplicate username is rejected", raises(sqlite3.IntegrityError, create_user, conn, "admin_one", PASSWORD, "admin"))
        check("staff user without an office is rejected by the database",
              raises(sqlite3.IntegrityError, create_user, conn, "staff_one", PASSWORD, "staff"))
    finally:
        conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)