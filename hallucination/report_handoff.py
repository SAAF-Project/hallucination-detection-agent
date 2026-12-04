"""Load a single finding from a separately pinned report handoff."""

from __future__ import annotations

from hashlib import sha256
from os import fstat
from pathlib import Path
import re
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo

from .finding_io import parse_finding
from .json_contract import loads


MANIFEST = "provenance.json"
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_MEMBER_BYTES = 8 * 1024 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")
FINDING_ID = re.compile(r"F-[0-9]{2,12}")


def _read_member(archive: ZipFile, item: ZipInfo) -> bytes:
    if item.file_size > MAX_MEMBER_BYTES or item.compress_type != ZIP_STORED:
        raise ValueError("Report handoff member exceeds the supported size or compression.")
    with archive.open(item) as stream:
        content = stream.read(MAX_MEMBER_BYTES + 1)
    if len(content) != item.file_size or len(content) > MAX_MEMBER_BYTES:
        raise ValueError("Report handoff member size differs from the declared size.")
    return content


def load_report_finding(path: Path, manifest_sha256: str, finding_id: str) -> tuple[dict, dict]:
    """Verify the trusted manifest and selected finding's bytes before analysis."""
    manifest_sha256 = manifest_sha256.lower()
    if not SHA256.fullmatch(manifest_sha256) or not FINDING_ID.fullmatch(finding_id):
        raise ValueError("Provide the approved manifest SHA-256 and one finding ID, such as F-01.")
    try:
        with path.open("rb") as source:
            if fstat(source.fileno()).st_size > MAX_ARCHIVE_BYTES:
                raise ValueError("Report handoff archive exceeds the supported size.")
            with ZipFile(source) as archive:
                items = {item.filename: item for item in archive.infolist()}
                if len(items) != len(archive.infolist()) or MANIFEST not in items:
                    raise ValueError("Report handoff requires a unique provenance manifest and unique members.")
                raw_manifest = _read_member(archive, items[MANIFEST])
                if sha256(raw_manifest).hexdigest() != manifest_sha256:
                    raise ValueError("Report handoff manifest does not match the approved SHA-256.")
                manifest = loads(raw_manifest.decode("utf-8"))
                entries = _manifest_entries(manifest)
                if set(items) != {MANIFEST, *(entry["path"] for entry in entries.values())}:
                    raise ValueError("Report handoff members do not match the approved manifest.")
                if finding_id not in entries:
                    raise ValueError("The chosen finding is absent from the approved report handoff.")
                selected = entries[finding_id]
                finding_bytes = _read_member(archive, items[selected["path"]])
    except (BadZipFile, EOFError, RuntimeError) as error:
        raise ValueError("Report handoff archive could not be read.") from error

    if sha256(finding_bytes).hexdigest() != selected["finding_sha256"]:
        raise ValueError("Selected finding does not match the SHA-256 in the approved manifest.")
    finding = parse_finding(finding_bytes.decode("utf-8"), selected["path"])
    if finding["id"] != finding_id:
        raise ValueError("Selected finding content identifies a different finding.")
    evidence = {
        "format": "saaf.crg.report-handoff/v1",
        "manifest_sha256": manifest_sha256,
        "source_report_sha256": manifest["source_report_sha256"],
        "finding_sha256": selected["finding_sha256"],
        "report_pointers": selected["source_pointers"],
        "producer_review_status": manifest["review_status"],
        "producer_verification_status": manifest["verification_status"],
    }
    return finding, evidence


def _manifest_entries(manifest: object) -> dict[str, dict]:
    if not isinstance(manifest, dict) or type(manifest.get("version")) is not int or manifest["version"] != 1:
        raise ValueError("Unsupported report handoff manifest version.")
    report_hash = manifest.get("source_report_sha256")
    if (not isinstance(report_hash, str) or not SHA256.fullmatch(report_hash)
            or manifest.get("review_status") != "pending_human_review"
            or manifest.get("verification_status") != "not_assessed"
            or not isinstance(manifest.get("findings"), list)):
        raise ValueError("Report handoff manifest has missing or incompatible provenance.")
    entries = {}
    for entry in manifest["findings"]:
        if not isinstance(entry, dict):
            raise ValueError("Report handoff finding metadata must be an object.")
        name, digest, pointers = (entry.get(field) for field in ("id", "finding_sha256", "source_pointers"))
        if (not isinstance(name, str) or not FINDING_ID.fullmatch(name) or name in entries
                or entry.get("path") != f"findings/{name}.json"
                or not isinstance(digest, str) or not SHA256.fullmatch(digest)
                or not isinstance(pointers, list) or not pointers
                or not all(isinstance(pointer, str) and pointer.startswith("/") for pointer in pointers)
                or entry.get("evidence_references_status") != "not_supplied"):
            raise ValueError("Report handoff requires unique finding IDs, digests and source pointers.")
        entries[name] = entry
    return entries
