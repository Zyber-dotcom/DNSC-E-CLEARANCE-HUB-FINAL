"""Manifest verification tests (R14). Run from the project root with:  python -m tests.test_manifest

Optional: set STARTER_HMAC_KEY to the demo key from the starter kit README to also test
the instructor's own signed files. The key is read from the environment, never stored here.
"""
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from app import config, db
from app.manifest import (
    ManifestError, build_manifest, compute_signature, manifest_path_for, verify_file,
)

results = []


def check(name, passed):
    results.append(passed)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}")


def code_of(func, *args):
    """Return the ManifestError code raised by func, 'OK' if nothing was raised."""
    try:
        func(*args)
    except ManifestError as error:
        return error.code
    return "OK"


def make_signed_file(folder, key, name="library_test.xml", content=b"<borrowers><borrower/></borrowers>"):
    path = Path(folder) / name
    path.write_bytes(content)
    manifest = build_manifest(path, "library", 1, key)
    manifest_path_for(path).write_text(json.dumps(manifest), encoding="utf-8")
    return path


def edit_manifest(path, **changes):
    """Change manifest fields WITHOUT re-signing (like an attacker would)."""
    mpath = manifest_path_for(path)
    data = json.loads(mpath.read_text(encoding="utf-8"))
    data.update(changes)
    mpath.write_text(json.dumps(data), encoding="utf-8")


def write_signed_fields(path, key, **changes):
    """Write a manifest with these changes AND a valid signature (a careful attacker or buggy office)."""
    mpath = manifest_path_for(path)
    data = json.loads(mpath.read_text(encoding="utf-8"))
    data.update(changes)
    data["signature"] = compute_signature(data, key)
    mpath.write_text(json.dumps(data), encoding="utf-8")


KEY = secrets.token_hex(16)  # a throwaway key made fresh for each test run

with tempfile.TemporaryDirectory() as tmp:
    db_path = Path(tmp) / "test.db"
    db.init_db(db_path)
    conn = db.get_connection(db_path)
    try:
        # --- the good case ---------------------------------------------------
        good = make_signed_file(tmp, KEY, "good.xml")
        manifest = verify_file(good, KEY, conn)
        check("valid file, manifest and key are accepted", manifest["file"] == "good.xml")
        check("verifying twice is fine (verification alone does not use up the nonce)",
              code_of(verify_file, good, KEY, conn) == "OK")

        # --- tampering -------------------------------------------------------
        tampered = make_signed_file(tmp, KEY, "tampered.xml")
        tampered.write_bytes(tampered.read_bytes() + b"<borrower/>")
        check("file changed after signing is rejected (HASH_MISMATCH)",
              code_of(verify_file, tampered, KEY, conn) == "HASH_MISMATCH")

        forged = make_signed_file(tmp, KEY, "forged.xml")
        edit_manifest(forged, record_count=999)
        check("manifest edited without re-signing is rejected (BAD_SIGNATURE)",
              code_of(verify_file, forged, KEY, conn) == "BAD_SIGNATURE")

        rehash = make_signed_file(tmp, KEY, "rehash.xml")
        rehash.write_bytes(b"<borrowers/>")
        edit_manifest(rehash, sha256="0" * 64)
        check("attacker who edits the file AND the hash still fails (BAD_SIGNATURE)",
              code_of(verify_file, rehash, KEY, conn) == "BAD_SIGNATURE")

        check("wrong key is rejected (BAD_SIGNATURE)",
              code_of(verify_file, good, secrets.token_hex(16), conn) == "BAD_SIGNATURE")

        # --- file name binding -----------------------------------------------
        renamed = Path(tmp) / "renamed.xml"
        renamed.write_bytes(good.read_bytes())
        manifest_path_for(renamed).write_text(manifest_path_for(good).read_text(encoding="utf-8"), encoding="utf-8")
        check("valid manifest copied to a different file name is rejected (FILENAME_MISMATCH)",
              code_of(verify_file, renamed, KEY, conn) == "FILENAME_MISMATCH")

        # --- missing and malformed pieces -----------------------------------
        lonely = Path(tmp) / "lonely.xml"
        lonely.write_bytes(b"<x/>")
        check("file without a manifest is rejected (MANIFEST_MISSING)",
              code_of(verify_file, lonely, KEY, conn) == "MANIFEST_MISSING")
        check("manifest without a file is rejected (FILE_MISSING)",
              code_of(verify_file, Path(tmp) / "nothing.xml", KEY, conn) == "FILE_MISSING")

        garbage = make_signed_file(tmp, KEY, "garbage.xml")
        manifest_path_for(garbage).write_text("this is not json", encoding="utf-8")
        check("manifest that is not JSON is rejected (MANIFEST_INVALID)",
              code_of(verify_file, garbage, KEY, conn) == "MANIFEST_INVALID")

        short = make_signed_file(tmp, KEY, "short.xml")
        data = json.loads(manifest_path_for(short).read_text(encoding="utf-8"))
        del data["nonce"]
        manifest_path_for(short).write_text(json.dumps(data), encoding="utf-8")
        check("manifest missing a field is rejected (MANIFEST_INVALID)",
              code_of(verify_file, short, KEY, conn) == "MANIFEST_INVALID")

        extra = make_signed_file(tmp, KEY, "extra.xml")
        write_signed_fields(extra, KEY, admin=True)
        check("correctly signed manifest with an unexpected field is rejected (allow-list)",
              code_of(verify_file, extra, KEY, conn) == "MANIFEST_INVALID")

        wrong_source = make_signed_file(tmp, KEY, "source.xml")
        write_signed_fields(wrong_source, KEY, source="hr_department")
        check("correctly signed manifest with a source not on the allow-list is rejected",
              code_of(verify_file, wrong_source, KEY, conn) == "MANIFEST_INVALID")

        bool_count = make_signed_file(tmp, KEY, "bool.xml")
        write_signed_fields(bool_count, KEY, record_count=True)
        check("record_count of true (a boolean, not a number) is rejected",
              code_of(verify_file, bool_count, KEY, conn) == "MANIFEST_INVALID")

        try:
            verify_file(good, "", conn)
            empty_key_refused = False
        except ValueError:
            empty_key_refused = True
        check("an empty HMAC key is refused instead of silently accepted", empty_key_refused)

        # --- replay ----------------------------------------------------------
        replay = make_signed_file(tmp, KEY, "replay.xml")
        nonce = json.loads(manifest_path_for(replay).read_text(encoding="utf-8"))["nonce"]
        check("a fresh nonce is accepted", code_of(verify_file, replay, KEY, conn) == "OK")
        conn.execute(
            "INSERT INTO import_batches (source, file_name, file_sha256, nonce, imported_at) VALUES (?, ?, ?, ?, ?)",
            ("LIBRARY", "replay.xml", "x", nonce, "2026-11-22T00:00:00Z"))
        conn.commit()
        check("the same file after it was imported is rejected (REPLAY)",
              code_of(verify_file, replay, KEY, conn) == "REPLAY")

        # --- the instructor's own files ---------------------------------------
        kit = config.BASE_DIR / "starter_kit"
        library = kit / "drop_folder" / "library_export_2026-11-20.xml"
        accounting = kit / "drop_folder" / "accounting_balances_2026-11-20.csv"
        tamper = kit / "tamper_tests" / "accounting_balances_2026-11-20.csv"
        check("instructor's files are rejected under our own key (they use the demo key)",
              code_of(verify_file, library, KEY, conn) == "BAD_SIGNATURE")

        demo_key = os.environ.get("STARTER_HMAC_KEY", "")
        if demo_key:
            check("instructor's Library file verifies with the demo key", code_of(verify_file, library, demo_key, conn) == "OK")
            check("instructor's Accounting file verifies with the demo key", code_of(verify_file, accounting, demo_key, conn) == "OK")
            check("instructor's tampered Accounting file is rejected (HASH_MISMATCH)",
                  code_of(verify_file, tamper, demo_key, conn) == "HASH_MISMATCH")
            same = all(
                compute_signature(m, demo_key) == m["signature"]
                for m in (json.loads(manifest_path_for(p).read_text(encoding="utf-8")) for p in (library, accounting)))
            check("our signature calculation matches the instructor's exactly", same)
        else:
            print("[SKIP] 4 tests on the instructor's files: set STARTER_HMAC_KEY to run them")
    finally:
        conn.close()

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)