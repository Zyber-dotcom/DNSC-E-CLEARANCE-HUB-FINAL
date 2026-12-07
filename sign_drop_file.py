"""Plays the part of an office: writes a signed manifest next to an export file.

Usage:  python sign_drop_file.py drop_folder\\library_export_2026-11-20.xml library
        python sign_drop_file.py drop_folder\\accounting_balances_2026-11-20.csv accounting
"""
import csv
import json
import sys
import xml.etree.ElementTree as ET

from app import config
from app.manifest import ALLOWED_SOURCES, build_manifest, manifest_path_for

if len(sys.argv) != 3 or sys.argv[2] not in ALLOWED_SOURCES:
    sys.exit(f"Usage: python sign_drop_file.py <file> <{'|'.join(sorted(ALLOWED_SOURCES))}>")
file_path, source = sys.argv[1], sys.argv[2]

try:
    if source == "library":
        record_count = len(ET.parse(file_path).getroot().findall("borrower"))
    else:
        with open(file_path, newline="", encoding="utf-8") as f:
            record_count = len(list(csv.DictReader(f)))
except (OSError, ET.ParseError, UnicodeDecodeError, csv.Error) as error:
    sys.exit(f"Cannot read {file_path}: {error}")

manifest = build_manifest(file_path, source, record_count, config.HUB_HMAC_KEY)
manifest_path = manifest_path_for(file_path)
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"Signed {file_path}: {record_count} records, source={source}")
print(f"Wrote {manifest_path}")