#!/usr/bin/env python3
"""Check that every canonical public capability has a Visualization audit row."""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MATRIX = ROOT / "docs" / "visualization_evaluation_plan_v1.md"
SECTION = "## Shared API result coverage audit"
WIRE_ID = re.compile(r"`(plume\.[A-Za-z0-9.-]+@\d+)`")


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from exhaust_plume.contracts.capability import CANONICAL_CAPABILITY_REGISTRY

    text = MATRIX.read_text(encoding="utf-8")
    if SECTION not in text:
        print(f"Missing Visualization coverage section: {SECTION}", file=sys.stderr)
        return 1
    ####

    section = text.split(SECTION, 1)[1]
    section = section.split("\n## ", 1)[0]
    documented: dict[str, int] = {}
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        ####
        first_cell = line.split("|", 2)[1]
        for wire_id in WIRE_ID.findall(first_cell):
            documented[wire_id] = documented.get(wire_id, 0) + 1
        ####
    ####

    registered = set(CANONICAL_CAPABILITY_REGISTRY)
    missing = sorted(registered - documented.keys())
    duplicate = sorted(
        wire_id for wire_id in registered if documented.get(wire_id, 0) > 1
    )
    unknown = sorted(documented.keys() - registered)

    if missing or duplicate or unknown:
        if missing:
            print("Missing matrix rows:", ", ".join(missing), file=sys.stderr)
        ####
        if duplicate:
            print("Duplicate matrix rows:", ", ".join(duplicate), file=sys.stderr)
        ####
        if unknown:
            print("Unknown matrix capability IDs:", ", ".join(unknown), file=sys.stderr)
        ####
        return 1
    ####

    print(
        "Visualization API matrix covers all "
        f"{len(registered)} canonical capability IDs exactly once."
    )
    return 0
####


if __name__ == "__main__":
    raise SystemExit(main())
####
