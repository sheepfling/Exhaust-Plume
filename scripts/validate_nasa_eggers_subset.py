#!/usr/bin/env python3
"""Verify and summarize the staged NASA Eggers axisymmetric jet tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TextIO

from exhaust_plume.validation.nasa_eggers import load_nasa_eggers_subset


def main() -> int:
    repository = Path(__file__).resolve().parents[1]
    validation = repository / "docs/validation"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--subset",
        type=Path,
        default=validation / "supplements/nasa_eggers_mach222_axisymmetric_v1.zip",
        help="Eggers subset ZIP path",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=validation / "nasa_eggers_mach222_validation_candidate_v1.json",
        help="Eggers validation-candidate manifest path",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the machine-readable intake report to this path instead of stdout",
    )
    arguments = parser.parse_args()
    dataset = load_nasa_eggers_subset(arguments.subset, arguments.manifest)
    report = json.dumps(dataset.as_report(), indent=2, sort_keys=True) + "\n"
    if arguments.output is None:
        print(report, end="")
    else:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        stream: TextIO
        with arguments.output.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(report)
        ####
    ####
    return 0
####


if __name__ == "__main__":
    raise SystemExit(main())
####
