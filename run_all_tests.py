"""Runs every test suite in tests/ and prints a combined R17 test report summary.

Usage:  python run_all_tests.py
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

TEST_MODULES = [
    "tests.test_schema",
    "tests.test_security",
    "tests.test_students",
    "tests.test_registrar_client",
    "tests.test_manifest",
    "tests.test_library_importer",
    "tests.test_library_import",
    "tests.test_accounting",
    "tests.test_failsafe",
    "tests.test_clearance",
    "tests.test_auth",
    "tests.test_api",
    "tests.test_writes",
    "tests.test_ui",
    "tests.test_vue_app",
    "tests.test_admin",
    "tests.test_deadline",
    "tests.test_reports",
    "tests.test_slip",
    "tests.test_automation",
]

SUMMARY_PATTERN = re.compile(r"(\d+)\s+of\s+(\d+)\s+checks\s+passed")


def main():
    total_passed = 0
    total_checks = 0
    failed_suites = []

    print("=" * 72)
    print("DNSC e-Clearance Hub - Full Automated Test Suite (R17)")
    print("=" * 72)

    for module in TEST_MODULES:
        proc = subprocess.run(
            [sys.executable, "-m", module],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        match = SUMMARY_PATTERN.search(output)
        if match:
            passed = int(match.group(1))
            checks = int(match.group(2))
            total_passed += passed
            total_checks += checks
            status = "PASS" if proc.returncode == 0 and passed == checks else "FAIL"
            print(f"[{status}] {module:<30} {passed}/{checks} checks")
        else:
            status = "PASS" if proc.returncode == 0 else "FAIL"
            print(f"[{status}] {module:<30} (exit code {proc.returncode})")

        if proc.returncode != 0:
            failed_suites.append((module, output.strip()))

    print("-" * 72)
    print(f"Suites run : {len(TEST_MODULES)} | Passed: {len(TEST_MODULES) - len(failed_suites)} | Failed: {len(failed_suites)}")
    print(f"Total checks passed: {total_passed} of {total_checks}")
    print("=" * 72)

    if failed_suites:
        for module, details in failed_suites:
            print(f"\n--- Failure details for {module} ---")
            print(details)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())