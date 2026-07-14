"""Local per-game result ledger and standings calculations.

Results are keyed by the original 1..30 schedule game number.  The original
week/slot never changes; ``played_week`` and ``played_slot`` record where a
make-up or early game was actually played.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from .divisions import Division, get_division
from .schedule import TOTAL_GAMES, build_schedule
from .standings import PlayerStanding, Snapshot, load_snapshot

_RESULTS_DIR = Path(__file__).resolve().parent / "data" / "results"
LedgerMode = Literal["full", "snapshot_delta"]


@dataclass(frozen=True)
class MatchResult:
    """One completed best-of-three match."""

    game_no: int
    legs_a: int
    legs_b: int
    played_on: str | None = None
    played_week: int | None = None
    played_slot: int | None = None
    source: str = "local"
    source_match_id: str | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        if not 1 <= self.game_no <= TOTAL_GAMES:
            raise ValueError(f"game_no must be 1..{TOTAL_GAMES}")
        if sorted((self.legs_a, self.legs_b)) not in ([0, 2], [1, 2]):
            raise ValueError("a completed best-of-three score must be 2-0 or 2-1")
        if self.played_week is not None and self.played_week < 1:
            raise ValueError("played_week must be positive")
        if self.played_slot is not None and self.played_slot < 1:
            raise ValueError("played_slot must be positive")
        if self.played_on:
            date.fromisoformat(self.played_on)

    @property
    def winner_is_a(self) -> bool:
        return self.legs_a > self.legs_b


@dataclass
class ResultLedger:
    division: str
    mode: LedgerMode = "snapshot_delta"
    snapshot_fetched: str | None = None
    updated: str = field(default_factory=lambda: date.today().isoformat())
    results: list[MatchResult] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mode not in ("full", "snapshot_delta"):
            raise ValueError("mode must be 'full' or 'snapshot_delta'")
        game_numbers = [r.game_no for r in self.results]
        if len(game_numbers) != len(set(game_numbers)):
            raise ValueError("a ledger cannot contain two results for one game_no")

    def by_game_no(self) -> dict[int, MatchResult]:
        return {r.game_no: r for r in self.results}

    def record(self, result: MatchResult, *, replace: bool = False) -> None:
        current = self.by_game_no().get(result.game_no)
        if current and not replace:
            raise ValueError(
                f"game {result.game_no} already has a result; use --replace to change it"
            )
        self.results = [r for r in self.results if r.game_no != result.game_no]
        self.results.append(result)
        self.results.sort(key=lambda r: r.game_no)
        self.updated = date.today().isoformat()

    def delete(self, game_no: int) -> None:
        if game_no not in self.by_game_no():
            raise ValueError(f"game {game_no} has no recorded result")
        self.results = [r for r in self.results if r.game_no != game_no]
        self.updated = date.today().isoformat()


def results_path(division_key: str) -> Path:
    return _RESULTS_DIR / f"{division_key}.json"


def load_results(
    division_key: str,
    path: Path | None = None,
    *,
    default_mode: LedgerMode = "snapshot_delta",
) -> ResultLedger:
    source = path or results_path(division_key)
    if not source.exists():
        return ResultLedger(division=division_key, mode=default_mode)
    raw = json.loads(source.read_text(encoding="utf-8"))
    return ResultLedger(
        division=raw["division"],
        mode=raw.get("mode", "snapshot_delta"),
        snapshot_fetched=raw.get("snapshot_fetched"),
        updated=raw.get("updated", date.today().isoformat()),
        results=[MatchResult(**item) for item in raw.get("results", [])],
    )


def save_results(ledger: ResultLedger, path: Path | None = None) -> Path:
    target = path or results_path(ledger.division)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "division": ledger.division,
        "mode": ledger.mode,
        "snapshot_fetched": ledger.snapshot_fetched,
        "updated": ledger.updated,
        "results": [asdict(r) for r in sorted(ledger.results, key=lambda r: r.game_no)],
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def _game_map() -> dict[int, object]:
    return {game.game_no: game for week in build_schedule() for game in week.games}


def _blank_totals(division: Division) -> dict[int, dict[str, int]]:
    return {
        seat: {"wins": 0, "losses": 0, "leg_wins": 0, "leg_losses": 0}
        for seat in division.players
    }


def _snapshot_totals(
    division: Division, snapshot: Snapshot
) -> dict[int, dict[str, int]]:
    by_name = {row.name: row for row in snapshot.for_division(division.name)}
    totals = _blank_totals(division)
    for seat, name in division.players.items():
        row = by_name.get(name)
        if row:
            totals[seat] = {
                "wins": row.wins,
                "losses": row.losses,
                "leg_wins": row.leg_wins,
                "leg_losses": row.leg_losses,
            }
    return totals


def standings_from_results(
    division: Division,
    ledger: ResultLedger,
    snapshot: Snapshot | None = None,
) -> list[PlayerStanding]:
    """Calculate standings from a full ledger or as deltas over a snapshot."""
    if ledger.mode == "snapshot_delta":
        if snapshot is None:
            raise ValueError("snapshot_delta ledgers require a standings snapshot")
        totals = _snapshot_totals(division, snapshot)
    else:
        totals = _blank_totals(division)

    games = _game_map()
    for result in ledger.results:
        game = games[result.game_no]
        winner = game.a if result.winner_is_a else game.b
        loser = game.b if result.winner_is_a else game.a
        totals[winner]["wins"] += 1
        totals[loser]["losses"] += 1
        totals[game.a]["leg_wins"] += result.legs_a
        totals[game.a]["leg_losses"] += result.legs_b
        totals[game.b]["leg_wins"] += result.legs_b
        totals[game.b]["leg_losses"] += result.legs_a

    ordered = sorted(
        division.players,
        key=lambda seat: (
            -totals[seat]["wins"],
            -(totals[seat]["leg_wins"] - totals[seat]["leg_losses"]),
            -totals[seat]["leg_wins"],
            division.name_for(seat).casefold(),
        ),
    )
    rows: list[PlayerStanding] = []
    for rank, seat in enumerate(ordered, 1):
        stat = totals[seat]
        rows.append(
            PlayerStanding(
                division=division.name,
                rank=rank,
                name=division.name_for(seat),
                pts=stat["wins"],
                matches=stat["wins"] + stat["losses"],
                wins=stat["wins"],
                losses=stat["losses"],
                leg_wins=stat["leg_wins"],
                leg_count=stat["leg_wins"] + stat["leg_losses"],
                mpr="-",
            )
        )
    return rows


def result_display(result: MatchResult, division: Division) -> str:
    game = _game_map()[result.game_no]
    winner = game.a if result.winner_is_a else game.b
    loser = game.b if result.winner_is_a else game.a
    winner_legs = max(result.legs_a, result.legs_b)
    loser_legs = min(result.legs_a, result.legs_b)
    return (
        f"{division.name_for(winner)} def. {division.name_for(loser)} "
        f"{winner_legs}-{loser_legs}"
    )


def _parse_score(value: str) -> tuple[int, int]:
    try:
        left, right = value.split("-", 1)
        return int(left), int(right)
    except (ValueError, AttributeError) as exc:
        raise argparse.ArgumentTypeError("score must look like 2-0 or 1-2") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Record and review local dart results")
    sub = parser.add_subparsers(dest="command", required=True)

    list_cmd = sub.add_parser("list", help="show recorded results")
    list_cmd.add_argument("--division", default="legion-1")

    record = sub.add_parser("record", help="record a completed schedule game")
    record.add_argument("--division", default="legion-1")
    record.add_argument("--game", type=int, required=True)
    record.add_argument("--score", type=_parse_score, required=True)
    record.add_argument("--played-on")
    record.add_argument("--played-week", type=int)
    record.add_argument("--played-slot", type=int)
    record.add_argument("--notes", default="")
    record.add_argument("--replace", action="store_true")

    delete = sub.add_parser("delete", help="delete one recorded result")
    delete.add_argument("--division", default="legion-1")
    delete.add_argument("--game", type=int, required=True)

    args = parser.parse_args()
    division = get_division(args.division)
    ledger = load_results(division.key)
    if args.command == "list":
        games = _game_map()
        for result in ledger.results:
            game = games[result.game_no]
            played = f"played Wk {result.played_week}" if result.played_week else ""
            print(
                f"Game {result.game_no:>2} {game.matchup:<5}  "
                f"{result_display(result, division)}  {played}".rstrip()
            )
        return
    if args.command == "record":
        legs_a, legs_b = args.score
        ledger.record(
            MatchResult(
                game_no=args.game,
                legs_a=legs_a,
                legs_b=legs_b,
                played_on=args.played_on,
                played_week=args.played_week,
                played_slot=args.played_slot,
                notes=args.notes,
            ),
            replace=args.replace,
        )
    else:
        ledger.delete(args.game)
    path = save_results(ledger)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
