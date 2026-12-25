#!/usr/bin/env python3
"""Verify and summarize the staged NASA THX5 SMC020 data subset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TextIO

from exhaust_plume.validation.nasa_thx5 import load_nasa_thx5_subset


def main() -> int:
    repository = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--subset",
        type=Path,
        default=repository / "docs/validation/supplements/nasa_thx5_smc020_2001_v1.zip",
        help="THX5 subset ZIP path",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=repository / "docs/validation/nasa_thx5_mach2_2001_validation_v1.json",
        help="THX5 validation manifest path",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the machine-readable intake report to this path instead of stdout",
    )
    arguments = parser.parse_args()
    dataset = load_nasa_thx5_subset(arguments.subset, arguments.manifest)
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
