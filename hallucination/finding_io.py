"""
Finding I/O
===========

Load and save audit findings conforming to
``outputs/schemas/finding-schema.json``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from .json_contract import loads


REQUIRED_FIELDS = ("id", "title", "risk_rating", "observation", "recommendation")


def load_finding(path: Path) -> dict[str, Any]:
    """Load a finding JSON file and validate required fields.

    Args:
        path: Path to a JSON file conforming to finding-schema.json.

    Returns:
        The finding as a dict.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If JSON is malformed or required fields are missing.
    """
    if not path.is_file():
        raise FileNotFoundError(f"Finding file not found: {path}")

    return parse_finding(path.read_text(encoding="utf-8"), str(path))


def parse_finding(text: str, source: str) -> dict[str, Any]:
    try:
        data = loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Malformed JSON in {source}: {e}") from e

    if not isinstance(data, dict):
        raise ValueError("Finding must be a JSON object.")
    missing = [f for f in REQUIRED_FIELDS
               if not isinstance(data.get(f), str) or not data[f].strip()]
    if missing:
        raise ValueError(f"Finding {source} missing required fields: {missing}")

    return data


def save_finding(finding: dict[str, Any], path: Path) -> None:
    """Write a finding JSON back to disk with stable formatting.

    Args:
        finding: Finding dict (may include hallucination_check extension).
        path: Destination path. Parent directory created if missing.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(json.dumps(finding, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def finding_text(finding: dict[str, Any]) -> str:
    """Concatenate title + observation + recommendation into one string.

    This is the input to the claim extractor.

    Args:
        finding: Finding dict.

    Returns:
        Single string, the three fields separated by blank lines.
    """
    parts = [
        str(finding.get("title", "")).strip(),
        str(finding.get("observation", "")).strip(),
        str(finding.get("recommendation", "")).strip(),
    ]
    return "\n\n".join(p for p in parts if p)
