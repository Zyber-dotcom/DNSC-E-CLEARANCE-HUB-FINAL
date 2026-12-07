-- DNSC e-Clearance Hub database schema (SQLite)
-- Dates are stored as TEXT in ISO format, e.g. 2026-11-22T10:30:00

CREATE TABLE IF NOT EXISTS students (
    student_id     TEXT PRIMARY KEY,
    last_name      TEXT NOT NULL,
    first_name     TEXT NOT NULL,
    middle_initial TEXT,
    program_code   TEXT NOT NULL,
    program_name   TEXT NOT NULL,
    year_level     INTEGER NOT NULL CHECK (year_level BETWEEN 1 AND 6),
    email          TEXT NOT NULL,
    reg_status     TEXT NOT NULL,
    synced_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS offices (
    office_code TEXT PRIMARY KEY,
    office_name TEXT NOT NULL
);

INSERT OR IGNORE INTO offices (office_code, office_name) VALUES
    ('LIBRARY', 'Library'),
    ('ACCOUNTING', 'Accounting / Cashier'),
    ('STUDENT_AFFAIRS', 'Student Affairs');

CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('student', 'staff', 'admin')),
    student_id    TEXT REFERENCES students (student_id),
    office_code   TEXT REFERENCES offices (office_code),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (role = 'student' AND student_id IS NOT NULL AND office_code IS NULL) OR
        (role = 'staff'   AND office_code IS NOT NULL AND student_id IS NULL) OR
        (role = 'admin'   AND student_id IS NULL AND office_code IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS clearance_records (
    student_id  TEXT NOT NULL REFERENCES students (student_id),
    office_code TEXT NOT NULL REFERENCES offices (office_code),
    status      TEXT NOT NULL CHECK (status IN ('CLEARED', 'HOLD')),
    reason      TEXT,
    source      TEXT NOT NULL CHECK (source IN ('IMPORT', 'MANUAL')),
    updated_at  TEXT NOT NULL,
    updated_by  INTEGER REFERENCES users (user_id),
    PRIMARY KEY (student_id, office_code),
    CHECK (status = 'CLEARED' OR (reason IS NOT NULL AND reason <> ''))
);

CREATE TABLE IF NOT EXISTS import_batches (
    batch_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    source         TEXT NOT NULL CHECK (source IN ('LIBRARY', 'ACCOUNTING')),
    file_name      TEXT NOT NULL,
    file_sha256    TEXT NOT NULL,
    nonce          TEXT NOT NULL UNIQUE,
    total_records  INTEGER NOT NULL DEFAULT 0,
    accepted_count INTEGER NOT NULL DEFAULT 0,
    rejected_count INTEGER NOT NULL DEFAULT 0,
    imported_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reject_log (
    reject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id  INTEGER NOT NULL REFERENCES import_batches (batch_id),
    row_ref   TEXT NOT NULL,
    reason    TEXT NOT NULL,
    raw_data  TEXT,
    logged_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES users (user_id),
    action      TEXT NOT NULL,
    student_id  TEXT REFERENCES students (student_id),
    office_code TEXT REFERENCES offices (office_code),
    detail      TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users (user_id),
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

-- Stored clearance slips: one per student, reused until expiration
CREATE TABLE IF NOT EXISTS clearance_slips (
    student_id   TEXT PRIMARY KEY REFERENCES students (student_id),
    token        TEXT NOT NULL,
    short_code   TEXT NOT NULL,
    issued_at    TEXT NOT NULL,
    expires_at   TEXT NOT NULL
);
