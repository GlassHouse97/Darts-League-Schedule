"""Constraint-aware make-up game placement suggestions."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from .results import ResultLedger, load_results
from .schedule import Game, TOTAL_WEEKS, build_schedule


@dataclass(frozen=True)
class PlayerConstraint:
    max_games: int = 3
    latest_slot: int | None = None


@dataclass(frozen=True)
class MakeupCandidate:
    week: int
    slot: int
    kind: str
    counts: dict[int, int]
    note: str


def _all_games() -> dict[int, Game]:
    return {game.game_no: game for week in build_schedule() for game in week.games}


def _active_games(week_no: int, ledger: ResultLedger, makeup_game: int) -> list[Game]:
    completed = ledger.by_game_no()
    week = build_schedule()[week_no - 1]
    return [
        game
        for game in week.games
        if game.game_no not in completed and game.game_no != makeup_game
    ]


def _seat_slots(
    active: list[Game], candidate_slot: int, kind: str, makeup: Game
) -> dict[int, list[int]]:
    slots = {seat: [] for seat in range(1, 7)}
    for game in active:
        slot = game.slot
        if kind == "extra" and slot >= candidate_slot:
            slot += 1
        slots[game.a].append(slot)
        slots[game.b].append(slot)
    slots[makeup.a].append(candidate_slot)
    slots[makeup.b].append(candidate_slot)
    return slots


def find_makeup_slots(
    game_no: int,
    ledger: ResultLedger,
    *,
    weeks: list[int] | None = None,
    default_max_games: int = 3,
    constraints: dict[int, PlayerConstraint] | None = None,
    allow_extra: bool = True,
) -> list[MakeupCandidate]:
    """Return valid placements, preferring vacated slots over extra games.

    A base slot is vacated when its original game has already been completed
    early or on another night. Extra placements insert a game before a base
    slot, shifting later games one position.
    """
    games = _all_games()
    if game_no not in games:
        raise ValueError(f"game_no must be 1..{len(games)}")
    if game_no in ledger.by_game_no():
        raise ValueError(f"game {game_no} is already complete")
    makeup = games[game_no]
    constraints = constraints or {}
    target_weeks = weeks or list(range(1, TOTAL_WEEKS + 1))
    candidates: list[MakeupCandidate] = []

    for week_no in target_weeks:
        if not 1 <= week_no <= TOTAL_WEEKS:
            raise ValueError(f"week must be 1..{TOTAL_WEEKS}")
        active = _active_games(week_no, ledger, game_no)
        occupied = {game.slot for game in active}
        placements = [(slot, "vacancy") for slot in range(1, 7) if slot not in occupied]
        # An open original slot is always cleaner than adding a seventh game.
        # Only consider insertion positions on nights with no vacancy.
        if allow_extra and not placements:
            placements.extend((slot, "extra") for slot in range(1, 8))

        for slot, kind in placements:
            seat_slots = _seat_slots(active, slot, kind, makeup)
            valid = True
            for seat, assigned in seat_slots.items():
                limit = constraints.get(
                    seat, PlayerConstraint(max_games=default_max_games)
                )
                if len(assigned) > limit.max_games:
                    valid = False
                    break
                if limit.latest_slot is not None and assigned:
                    if max(assigned) > limit.latest_slot:
                        valid = False
                        break
            if not valid:
                continue
            counts = {seat: len(assigned) for seat, assigned in seat_slots.items()}
            note = (
                f"use open base slot {slot}"
                if kind == "vacancy"
                else f"insert an extra game at position {slot}"
            )
            candidates.append(
                MakeupCandidate(
                    week=week_no, slot=slot, kind=kind, counts=counts, note=note
                )
            )

    candidates.sort(
        key=lambda item: (
            item.kind != "vacancy",
            max(item.counts.values()),
            item.week,
            item.slot,
        )
    )
    return candidates


def _seat_value(value: str) -> tuple[int, int]:
    try:
        seat, number = value.split(":", 1)
        return int(seat), int(number)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use SEAT:VALUE, for example 1:2") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Suggest make-up game placements")
    parser.add_argument("--division", default="legion-1")
    parser.add_argument("--game", type=int, required=True)
    parser.add_argument("--weeks", type=int, nargs="+")
    parser.add_argument("--max-games", type=int, default=3)
    parser.add_argument(
        "--player-limit", type=_seat_value, action="append", default=[],
        metavar="SEAT:MAX", help="per-player game limit (repeatable)",
    )
    parser.add_argument(
        "--latest-slot", type=_seat_value, action="append", default=[],
        metavar="SEAT:SLOT", help="player must finish by this slot (repeatable)",
    )
    parser.add_argument("--no-extra", action="store_true")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    limits = dict(args.player_limit)
    latest = dict(args.latest_slot)
    constraints = {
        seat: PlayerConstraint(
            max_games=limits.get(seat, args.max_games),
            latest_slot=latest.get(seat),
        )
        for seat in set(limits) | set(latest)
    }
    ledger = load_results(args.division)
    candidates = find_makeup_slots(
        args.game,
        ledger,
        weeks=args.weeks,
        default_max_games=args.max_games,
        constraints=constraints,
        allow_extra=not args.no_extra,
    )
    if not candidates:
        print("No valid placements satisfy those constraints.")
        return
    for candidate in candidates[: args.limit]:
        makeup = _all_games()[args.game]
        print(
            f"Week {candidate.week}, slot {candidate.slot}: {makeup.matchup} - "
            f"{candidate.note}; player totals "
            f"{makeup.a}={candidate.counts[makeup.a]}, "
            f"{makeup.b}={candidate.counts[makeup.b]}"
        )


if __name__ == "__main__":
    main()
