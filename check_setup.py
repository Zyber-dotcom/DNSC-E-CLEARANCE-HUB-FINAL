"""Step 1 check: confirms Python, libraries, folders, and starter kit files."""
import sys
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path

ROOT = Path(__file__).resolve().parent

FOLDERS = ["app", "data", "drop_folder", "archive", "logs", "tests", "docs", "starter_kit"]
LIBRARIES = ["flask", "python-dotenv", "requests"]
KIT_FILES = [
    "starter_kit/registrar_mock_api.py",
    "starter_kit/registrar_students.json",
    "starter_kit/verify_manifest.py",
    "starter_kit/drop_folder/library_export_2026-11-20.xml",
    "starter_kit/drop_folder/accounting_balances_2026-11-20.csv",
    "starter_kit/tamper_tests/accounting_balances_2026-11-20.csv",
]

problems = 0

print(f"Python {sys.version.split()[0]}")
if sys.prefix == sys.base_prefix:
    print("[WARN] Virtual environment is NOT active. Activate venv first.")
    problems += 1
else:
    print("[OK] Virtual environment is active")

for name in LIBRARIES:
    try:
        print(f"[OK] {name} {version(name)}")
    except PackageNotFoundError:
        print(f"[MISSING] {name} - run: pip install {name}")
        problems += 1

for folder in FOLDERS:
    if (ROOT / folder).is_dir():
        print(f"[OK] folder {folder}/")
    else:
        print(f"[MISSING] folder {folder}/")
        problems += 1

for path in KIT_FILES:
    if (ROOT / path).is_file():
        print(f"[OK] {path}")
    else:
        print(f"[MISSING] {path}")
        problems += 1

for name in (".gitignore", ".env.example", "requirements.txt"):
    if (ROOT / name).is_file():
        print(f"[OK] {name}")
    else:
        print(f"[MISSING] {name}")
        problems += 1

print()
print("Setup complete." if problems == 0 else f"{problems} problem(s) found. Fix them and run again.")