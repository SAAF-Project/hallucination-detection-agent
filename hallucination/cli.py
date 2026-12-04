"""
Hallucination Detection — CLI Entry Point
=========================================

Usage:
    python -m hallucination <finding.json>
    python -m hallucination <finding.json> --output annotated.json
    python -m hallucination <finding.json> --quiet

Exit codes:
    0 — OK (regardless of risk level)
    1 — usage error (bad args, missing file)
    2 — environment error (API key missing)
    3 — runtime error (API failure, malformed response)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .annotator import check_finding
from .finding_io import load_finding, save_finding
from .report_handoff import FINDING_ID, load_report_finding


def main(argv: list[str] | None = None) -> int:
    """Parse args, run the pipeline, print a summary."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.report_handoff is not None:
        if not args.manifest_sha256 or not FINDING_ID.fullmatch(args.finding_id or ""):
            parser.error("--report-handoff requires --manifest-sha256 and --finding-id such as F-01")
        output_path = args.output or args.report_handoff.with_name(f"{args.finding_id}_checked.json")
    else:
        if args.manifest_sha256 is not None or args.finding_id is not None:
            parser.error("--manifest-sha256 and --finding-id require --report-handoff")
        output_path = args.output or args.finding_path.with_name(
            args.finding_path.stem + "_checked" + args.finding_path.suffix
        )
    if output_path.exists() or output_path.is_symlink():
        print("ERROR: Output already exists; choose a new path to preserve earlier evidence.", file=sys.stderr)
        return 1

    try:
        handoff = None
        if args.report_handoff is not None:
            finding, handoff = load_report_finding(args.report_handoff, args.manifest_sha256, args.finding_id)
        else:
            finding = load_finding(args.finding_path)
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    try:
        annotated = check_finding(finding, input_handoff=handoff)
    except EnvironmentError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001 — CLI boundary
        print(f"ERROR during processing: {type(e).__name__}: {e}", file=sys.stderr)
        return 3

    try:
        save_finding(annotated, output_path)
    except (OSError, ValueError) as e:
        print(f"ERROR writing output: {e}", file=sys.stderr)
        return 3

    if not args.quiet:
        check = annotated["hallucination_check"]
        print(f"Finding:      {annotated.get('id', '?')}")
        print(f"Risk:         {check['overall_risk']}  (warning={check['warning']})")
        print(f"Claims:       {check['claims_checked']} total, {check['claims_verifiable']} verifiable")
        print(f"Flagged:      {len(check['flagged_claims'])}")
        print(f"Unverified:   {len(check['unverified_claims'])}")
        print(f"Summary:      {check['summary']}")
        print(f"Written to:   {output_path}")

    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m hallucination",
        description="Run hallucination detection on a SAAF audit finding.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("finding_path", nargs="?", type=Path, help="Path to a finding JSON file.")
    source.add_argument("--report-handoff", type=Path, help="Path to a saved-report finding bundle.")
    parser.add_argument("--manifest-sha256", help="SHA-256 of provenance.json from the approved evidence channel.")
    parser.add_argument("--finding-id", help="Finding to check from the report handoff.")
    parser.add_argument(
        "--output", "-o", type=Path, default=None,
        help="Where to write the annotated finding. Default: <input>_checked.json next to input.",
    )
    parser.add_argument("--quiet", "-q", action="store_true", help="Suppress stdout summary.")
    return parser


if __name__ == "__main__":
    sys.exit(main())
