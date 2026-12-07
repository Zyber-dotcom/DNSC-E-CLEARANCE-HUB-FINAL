"""Signed manifests for drop-folder files (R14).

Every export file has a partner file named <export>.manifest.json that holds the file's
SHA-256 fingerprint, a one-time nonce, and an HMAC signature. Nothing may be imported
until verify_file() accepts the file.
"""
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime
from pathlib import Path

ALLOWED_SOURCES = {"library", "accounting"}
MANIFEST_FIELDS = {"file", "source", "sha256", "record_count", "created_at", "nonce", "signature"}
HEX64 = re.compile(r"[0-9a-f]{64}")
NONCE_PATTERN = re.compile(r"[0-9a-f]{16,64}")


class ManifestError(Exception):
    """A file failed verification. .code says why; str(error) is a readable message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def manifest_path_for(file_path):
    return Path(str(file_path) + ".manifest.json")


def file_sha256(path):
    """SHA-256 fingerprint of a file, read in chunks so big files are fine."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def compute_signature(fields, key):
    """HMAC-SHA256 over the manifest without its signature (keys sorted, compact JSON)."""
    if not isinstance(key, str) or not key:
        raise ValueError("HMAC key is empty")
    unsigned = {name: value for name, value in fields.items() if name != "signature"}
    body = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key.encode("utf-8"), body, hashlib.sha256).hexdigest()


def build_manifest(file_path, source, record_count, key, nonce=None, created_at=None):
    """Create a signed manifest for a file (this is what an office's export job would do)."""
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"source must be one of {sorted(ALLOWED_SOURCES)}")
    path = Path(file_path)
    fields = {
        "file": path.name,
        "source": source,
        "sha256": file_sha256(path),
        "record_count": record_count,
        "created_at": created_at or datetime.now().astimezone().isoformat(timespec="seconds"),
        "nonce": nonce or secrets.token_hex(16),
    }
    fields["signature"] = compute_signature(fields, key)
    return fields


def _check_shape(manifest):
    """Allow-list check (R11): exactly the expected fields, each with the expected type."""
    def bad(message):
        raise ManifestError("MANIFEST_INVALID", message)

    if not isinstance(manifest, dict):
        bad("Manifest is not a JSON object")
    missing = MANIFEST_FIELDS - manifest.keys()
    extra = manifest.keys() - MANIFEST_FIELDS
    if missing or extra:
        bad(f"Manifest fields wrong (missing={sorted(missing)}, unexpected={sorted(extra)})")
    for name in ("file", "source", "sha256", "created_at", "nonce", "signature"):
        if not isinstance(manifest[name], str):
            bad(f"Manifest field '{name}' must be text")
    if manifest["source"] not in ALLOWED_SOURCES:
        bad(f"Manifest source '{manifest['source']}' is not allowed")
    if not HEX64.fullmatch(manifest["sha256"]) or not HEX64.fullmatch(manifest["signature"]):
        bad("Manifest sha256 or signature is not 64 hex characters")
    if not NONCE_PATTERN.fullmatch(manifest["nonce"]):
        bad("Manifest nonce is not valid hex")
    count = manifest["record_count"]
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        bad("Manifest record_count must be a whole number, 0 or more")
    try:
        datetime.fromisoformat(manifest["created_at"])
    except ValueError:
        bad("Manifest created_at is not a valid date and time")


def verify_file(file_path, key, conn):
    """Check a drop-folder file. Returns the manifest if OK, otherwise raises ManifestError.

    Checks, in order: files exist, manifest shape, signature, file name, file fingerprint,
    and that the nonce was never imported before (replay).
    """
    if not isinstance(key, str) or not key:
        raise ValueError("HMAC key is empty")
    path = Path(file_path)
    manifest_path = manifest_path_for(path)
    if not path.is_file():
        raise ManifestError("FILE_MISSING", f"File not found: {path}")
    if not manifest_path.is_file():
        raise ManifestError("MANIFEST_MISSING", f"No manifest next to {path.name}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError:
        raise ManifestError("MANIFEST_INVALID", "Manifest is not valid JSON") from None
    _check_shape(manifest)

    if not hmac.compare_digest(compute_signature(manifest, key), manifest["signature"]):
        raise ManifestError("BAD_SIGNATURE", "Manifest signature is invalid (wrong key or manifest was edited)")
    if manifest["file"] != path.name:
        raise ManifestError("FILENAME_MISMATCH", f"Manifest was signed for '{manifest['file']}', not '{path.name}'")
    if file_sha256(path) != manifest["sha256"]:
        raise ManifestError("HASH_MISMATCH", "File was altered after signing (hash mismatch)")

    seen = conn.execute("SELECT 1 FROM import_batches WHERE nonce = ?", (manifest["nonce"],)).fetchone()
    if seen:
        raise ManifestError("REPLAY", "This file was already imported (nonce reused)")
    return manifest

def read_checked_bytes(file_path, manifest):
    """Read the file ONCE and confirm those exact bytes match the signed fingerprint.

    verify_file() looked at the file a moment ago; this closes the gap in which someone
    could swap the file after verification but before we read it.
    """

    data = Path(file_path).read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise ManifestError("HASH_MISMATCH", "File changed after verification (hash mismatch)")
    return data


def verify_and_read(file_path, key, conn):
    """Verify a file, then return (manifest, file_bytes). Importers should always use this."""
    manifest = verify_file(file_path, key, conn)
    return manifest, read_checked_bytes(file_path, manifest)