"""Checks a drop-folder file against its signed manifest, using the Hub's own rules.

Usage:  python verify_drop_file.py drop_folder\\library_export_2026-11-20.xml
        python verify_drop_file.py <file> --key-env STARTER_HMAC_KEY   (use another key from an environment variable)
"""
import argparse
import os
import sys

from app import config, db
from app.manifest import ManifestError, verify_file

parser = argparse.ArgumentParser()
parser.add_argument("file")
parser.add_argument("--key-env", help="name of an environment variable holding the key (default: HUB_HMAC_KEY from .env)")
args = parser.parse_args()

key = os.environ.get(args.key_env, "") if args.key_env else config.HUB_HMAC_KEY
if not key:
    sys.exit(f"Key not found: set {args.key_env}")

db.init_db()
conn = db.get_connection()
try:
    manifest = verify_file(args.file, key, conn)
except ManifestError as error:
    print(f"REJECTED [{error.code}] {args.file}: {error}")
    sys.exit(1)
finally:
    conn.close()

print(f"OK {args.file}: signature, file name, hash and nonce all valid "
      f"({manifest['record_count']} records, source={manifest['source']})")