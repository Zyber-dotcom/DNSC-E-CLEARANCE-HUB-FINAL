"""Password hashing helpers (PBKDF2-SHA256 with a random salt)."""
from werkzeug.security import check_password_hash, generate_password_hash

MIN_PASSWORD_LENGTH = 8


def hash_password(password):
    """Return a salted PBKDF2 hash. Refuses passwords that are too short."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    return generate_password_hash(password, method="pbkdf2:sha256", salt_length=16)


def verify_password(password, stored_hash):
    """True if the password matches the stored hash."""
    return check_password_hash(stored_hash, password)