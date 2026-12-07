"""Look inside the Hub database without any extra tools (read-only).

Usage:  python show_db.py                      -> row count of every table
        python show_db.py clearance_records    -> first 20 rows of a table
        python show_db.py "SELECT ..."         -> run a SELECT query
"""
import sqlite3
import sys

from app import config

MAX_WIDTH = 40
HIDDEN_COLUMNS = {"password_hash"}   # never print these


def show(cursor):
    columns = [c[0] for c in cursor.description]
    rows = cursor.fetchall()
    cells = [[("***" if col in HIDDEN_COLUMNS else str(val if val is not None else "-"))[:MAX_WIDTH]
              for col, val in zip(columns, row)] for row in rows]
    widths = [max([len(col)] + [len(r[i]) for r in cells]) for i, col in enumerate(columns)]
    print("  ".join(col.ljust(w) for col, w in zip(columns, widths)))
    print("  ".join("-" * w for w in widths))
    for r in cells:
        print("  ".join(value.ljust(w) for value, w in zip(r, widths)))
    print(f"({len(rows)} row{'s' if len(rows) != 1 else ''})")


# mode=ro means read-only: nothing here can change the database
conn = sqlite3.connect(f"file:{config.DATABASE_PATH}?mode=ro", uri=True)
try:
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    arg = sys.argv[1] if len(sys.argv) > 1 else None

    if arg is None:
        for name in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            print(f"{name:<20} {count:>5} rows")
    elif arg in tables:   # only names found in the database itself are used
        show(conn.execute(f"SELECT * FROM {arg} LIMIT 20"))
    elif arg.strip().lower().startswith("select"):
        try:
            show(conn.execute(arg))
        except sqlite3.Error as error:
            sys.exit(f"SQL problem: {error}")
    else:
        sys.exit(f"'{arg}' is not a table. Tables: {', '.join(tables)}. Or give a SELECT query.")
finally:
    conn.close()