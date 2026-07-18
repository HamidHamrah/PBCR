#!/usr/bin/env python3
"""Bulk-update GEANT FRR carbon-intensity community values.

Example:
    uv run python update_ci_values.py --write 1835=100 680=20 559=100

Without --write the script runs in dry-run mode and only reports what it
would change.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
FRR_FILES = sorted(ROOT.glob("*/etc/frr/frr.conf"))
COMMUNITY_RE = re.compile(
    r"^(?P<prefix>\s*set community additive\s+)(?P<asn>\d+):(?P<value>\d+)(?P<suffix>\s*)$"
)


def parse_assignment(text: str) -> tuple[str, int]:
    if "=" not in text:
        raise argparse.ArgumentTypeError(
            f"Invalid mapping '{text}'. Use ASN=VALUE, for example 1835=100."
        )
    asn, value = text.split("=", 1)
    asn = asn.strip()
    value = value.strip()
    if not asn.isdigit() or not value.isdigit():
        raise argparse.ArgumentTypeError(
            f"Invalid mapping '{text}'. ASN and VALUE must both be integers."
        )
    return asn, int(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Update GEANT FRR CI community values in bulk."
    )
    parser.add_argument(
        "assignments",
        metavar="ASN=VALUE",
        nargs="+",
        type=parse_assignment,
        help="Mapping to apply, for example 1835=100",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the changes to disk. Without this flag the script is dry-run only.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    updates = dict(args.assignments)
    seen_asns: set[str] = set()
    changed_files = 0
    changed_lines = 0

    for frr_file in FRR_FILES:
        original = frr_file.read_text()
        updated_lines: list[str] = []
        file_changes: list[tuple[str, str, str]] = []

        for line in original.splitlines(keepends=True):
            stripped = line.rstrip("\n")
            match = COMMUNITY_RE.match(stripped)
            if not match:
                updated_lines.append(line)
                continue

            asn = match.group("asn")
            if asn not in updates:
                updated_lines.append(line)
                continue

            old_value = match.group("value")
            new_value = str(updates[asn])
            seen_asns.add(asn)

            if old_value == new_value:
                updated_lines.append(line)
                continue

            replacement = (
                f"{match.group('prefix')}{asn}:{new_value}{match.group('suffix')}\n"
            )
            updated_lines.append(replacement)
            file_changes.append((asn, old_value, new_value))

        if not file_changes:
            continue

        changed_files += 1
        changed_lines += len(file_changes)
        print(f"{frr_file.relative_to(ROOT)}")
        for asn, old_value, new_value in file_changes:
            print(f"  AS{asn}: {old_value} -> {new_value}")

        if args.write:
            frr_file.write_text("".join(updated_lines))

    missing = sorted(set(updates) - seen_asns)
    mode = "APPLIED" if args.write else "DRY-RUN"
    print(
        f"\n{mode}: {changed_lines} line(s) in {changed_files} file(s) "
        f"across {len(seen_asns)} ASNs."
    )
    if missing:
        print(f"Not found: {', '.join('AS' + asn for asn in missing)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
