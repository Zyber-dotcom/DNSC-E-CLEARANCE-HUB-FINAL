"""Creating and finding users."""
import re

from .security import hash_password

ALLOWED_ROLES = {"student", "staff", "admin"}
USERNAME_PATTERN = re.compile(r"[a-z0-9_.-]{3,30}")


def create_user(conn, username, password, role, student_id=None, office_code=None):
    """Validate the input, hash the password, and insert the user. Returns the new user_id."""
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("Username must be 3-30 characters: lowercase letters, digits, _ or .")
    if role not in ALLOWED_ROLES:
        raise ValueError(f"Role must be one of: {', '.join(sorted(ALLOWED_ROLES))}")

    password_hash = hash_password(password)
    cursor = conn.execute(
        "INSERT INTO users (username, password_hash, role, student_id, office_code) "
        "VALUES (?, ?, ?, ?, ?)",
        (username, password_hash, role, student_id, office_code),
    )
    conn.commit()
    return cursor.lastrowid


def find_user(conn, username):
    """Return the user row with this username, or None."""
    return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()