"""Generate results-only PDFs from actual DartConnect recaps."""

from __future__ import annotations

import argparse

from .output_paths import (
    results_pdf_path,
    validate_output_directory,
)
from .played_matches import load_played_snapshot
from .played_pdf import render_played_results_pdf


def main() -> None:
    snapshot = load_played_snapshot()
    divisions = snapshot.divisions()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--division", choices=divisions)
    parser.add_argument("--all", action="store_true")
    parser.add_argument(
        "--clean", action="store_true",
        help="remove existing PDFs from Finished Schedules before generating",
    )
    args = parser.parse_args()
    if not args.all and not args.division:
        parser.error("choose --all or --division")
    if args.clean:
        resolved = validate_output_directory()
        for pdf in resolved.glob("*.pdf"):
            pdf.unlink()
    selected = divisions if args.all else [args.division]
    for division in selected:
        out_path = results_pdf_path(division)
        render_played_results_pdf(division, snapshot, out_path)
        print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
