"""Creates the Hub database and lists its tables."""
from app import config, db

db.init_db()

conn = db.get_connection()
tables = conn.execute(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
).fetchall()
offices = conn.execute("SELECT office_code FROM offices ORDER BY office_code").fetchall()
conn.close()

print(f"Database ready at {config.DATABASE_PATH}")
print("Tables:")
for row in tables:
    print(f"  - {row['name']}")
print("Offices:", ", ".join(row["office_code"] for row in offices))