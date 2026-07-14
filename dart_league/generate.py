"""CLI: generate a printable schedule + standings PDF for a division.

Usage (from the project root, using the project venv):

    .venv/Scripts/python.exe -m dart_league.generate                # default division
    .venv/Scripts/python.exe -m dart_league.generate --division cue-bar-3
    .venv/Scripts/python.exe -m dart_league.generate --all          # every division
    .venv/Scripts/python.exe -m dart_league.generate --list         # show division keys
    .venv/Scripts/python.exe -m dart_league.generate --out some/where.pdf
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .divisions import DEFAULT_DIVISION, DIVISIONS, get_division
from .output_paths import schedule_pdf_path
from .pdf import render_pdf
from .results import load_results
from .schedule import validate_grid
from .standings import load_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--division", default=DEFAULT_DIVISION,
        choices=sorted(DIVISIONS.keys()),
        help="division key from divisions.py",
    )
    parser.add_argument(
        "--all", action="store_true",
        help="generate a PDF for every schedulable division",
    )
    parser.add_argument(
        "--list", action="store_true",
        help="list division keys and rosters, then exit",
    )
    parser.add_argument(
        "--out", type=Path, default=None,
        help="output PDF path (default: Finished Schedules/<Division> Schedule.pdf; "
             "ignored with --all)",
    )
    args = parser.parse_args()

    if args.list:
        for key, div in sorted(DIVISIONS.items()):
            print(f"{key:<24} {div.name}")
        return

    # Guard against the grid ever drifting from a valid round-robin.
    validate_grid()
    snapshot = load_snapshot()

    keys = sorted(DIVISIONS.keys()) if args.all else [args.division]
    for key in keys:
        division = get_division(key)
        out_path = (
            args.out if (args.out and not args.all)
            else schedule_pdf_path(division.name)
        )
        ledger = load_results(key)
        render_pdf(division, out_path, snapshot=snapshot, ledger=ledger)
        print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
