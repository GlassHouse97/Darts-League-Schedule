"""Generate combined schedule-status PDFs from actual DartConnect recaps.

Examples:

    .venv/Scripts/python.exe -m dart_league.generate_status --all --clean
    .venv/Scripts/python.exe -m dart_league.generate_status --division cue-bar-1
"""

from __future__ import annotations

import argparse
import json

from .played_matches import load_played_snapshot, slugify
from .played_pdf import render_played_results_pdf
from .output_paths import (
    FINISHED_SCHEDULES_DIR,
    SCHEDULE_SUMMARY_PATH,
    results_pdf_path,
    schedule_pdf_path,
    validate_output_directory,
)
from .schedule_plan import build_schedule_plan, plan_dict
from .schedule_status import build_division_schedule_status, report_dict
from .schedule_status_pdf import render_schedule_status_pdf
from .standings import load_snapshot


def _safe_clean_output() -> None:
    resolved = validate_output_directory()
    resolved.mkdir(parents=True, exist_ok=True)
    for pdf in resolved.glob("*.pdf"):
        pdf.unlink()
    if SCHEDULE_SUMMARY_PATH.exists():
        SCHEDULE_SUMMARY_PATH.unlink()


def main() -> None:
    played = load_played_snapshot()
    standings = load_snapshot()
    divisions = played.divisions()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--division", choices=[slugify(name) for name in divisions])
    parser.add_argument("--all", action="store_true")
    parser.add_argument(
        "--clean",
        action="store_true",
        help="remove existing Finished Schedules PDFs and summary first",
    )
    args = parser.parse_args()
    if not args.all and not args.division:
        parser.error("choose --all or --division")
    if args.clean:
        _safe_clean_output()

    selected = (
        divisions
        if args.all
        else [name for name in divisions if slugify(name) == args.division]
    )
    reports: list[dict] = []
    results_only: list[dict] = []
    for division in selected:
        roster = standings.for_division(division)
        if len(roster) != 6:
            out_path = results_pdf_path(division)
            render_played_results_pdf(division, played, out_path)
            results_only.append({
                "division": division,
                "players": len(roster),
                "reason": "The canonical schedule requires exactly six players.",
                "output": out_path.name,
            })
            print(f"Wrote {out_path} (results only; {len(roster)} players)")
            continue

        status = build_division_schedule_status(division, played, standings)
        plan = build_schedule_plan(status)
        out_path = schedule_pdf_path(division)
        render_schedule_status_pdf(status, standings, out_path, plan=plan)
        report = report_dict(status)
        report["working_plan"] = plan_dict(plan)
        reports.append(report)
        print(f"Wrote {out_path}")

    FINISHED_SCHEDULES_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": played.source,
        "recaps_fetched": played.fetched,
        "week_one_start": played.week_one_start,
        "divisions": reports,
        "results_only_divisions": results_only,
    }
    SCHEDULE_SUMMARY_PATH.write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {SCHEDULE_SUMMARY_PATH}")


if __name__ == "__main__":
    main()
