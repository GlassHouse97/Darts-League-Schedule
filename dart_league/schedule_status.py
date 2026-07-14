"""Match DartConnect recaps to the canonical 30-game schedule.

The fixed number grid remains untouched.  Because confirmed league seat
numbers are not available for the non-Legion divisions, this module infers a
working name-to-seat mapping from the week and order in which the published
recaps were played.  The inferred mapping is deliberately separate from
``divisions.SEAT_OVERRIDES``, which remains the only home for confirmed league
assignments.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from .played_matches import PlayedMatch, PlayedMatchSnapshot
from .schedule import Game, PAIRINGS, build_schedule
from .standings import Snapshot

ScheduleState = Literal[
    "played",
    "played_early",
    "played_late",
    "incomplete",
    "remaining",
]

_FIRST_GAME_FOR_PAIR = {
    frozenset(pair): index + 1 for index, pair in enumerate(PAIRINGS)
}


@dataclass(frozen=True)
class SeatInference:
    """Best-fit working seat assignment for one six-player division."""

    division: str
    players: dict[int, str]
    on_time_matches: int
    total_week_distance: int
    far_week_distance: int
    order_inversions: int
    order_descents: int
    prefix_distance: int
    equivalent_candidates: int

    @property
    def basis_note(self) -> str:
        if self.equivalent_candidates == 1:
            return "Best-fit seat order inferred from recap week and play order."
        return (
            "Working seat order inferred from recaps; "
            f"{self.equivalent_candidates} equally ranked mappings were possible."
        )


@dataclass(frozen=True)
class ScheduledGameStatus:
    """One original schedule slot and its matched recap, if any."""

    game: Game
    player_a: str
    player_b: str
    state: ScheduleState
    match: PlayedMatch | None = None
    actual_week: int | None = None
    legs_a: int | None = None
    legs_b: int | None = None

    @property
    def score(self) -> str:
        if self.legs_a is None or self.legs_b is None:
            return ""
        return f"{self.legs_a}-{self.legs_b}"

    @property
    def winner(self) -> str | None:
        if not self.match or self.match.sets_a == self.match.sets_b:
            return None
        return (
            self.match.player_a
            if self.match.sets_a > self.match.sets_b
            else self.match.player_b
        )

    @property
    def loser(self) -> str | None:
        if not self.winner:
            return None
        return self.player_b if self.winner == self.player_a else self.player_a


@dataclass(frozen=True)
class DivisionScheduleStatus:
    division: str
    inference: SeatInference
    games: list[ScheduledGameStatus]

    def counts(self) -> dict[str, int]:
        counts = {state: 0 for state in (
            "played", "played_early", "played_late", "incomplete", "remaining"
        )}
        for game in self.games:
            counts[game.state] += 1
        return counts


@dataclass(frozen=True)
class _Candidate:
    primary_score: tuple[int, int, int, int, int, int]
    tie_break: tuple[int, ...]
    players: dict[int, str]
    game_numbers: list[int]

    @property
    def sort_key(self) -> tuple[int, ...]:
        return self.primary_score + self.tie_break


def _all_games() -> list[Game]:
    return [game for week in build_schedule() for game in week.games]


def _game_numbers_for_matches(
    name_to_seat: dict[str, int], matches: list[PlayedMatch]
) -> list[int]:
    occurrence: dict[frozenset[int], int] = defaultdict(int)
    game_numbers: list[int] = []
    for match in sorted(matches, key=lambda item: item.sort_key):
        pair = frozenset((
            name_to_seat[match.player_a],
            name_to_seat[match.player_b],
        ))
        pair_occurrence = occurrence[pair]
        if pair_occurrence >= 2:
            raise ValueError(
                f"more than two recaps found for {match.player_a} / {match.player_b}"
            )
        occurrence[pair] += 1
        game_numbers.append(_FIRST_GAME_FOR_PAIR[pair] + 15 * pair_occurrence)
    return game_numbers


def _candidate(
    roster: list[str],
    matches: list[PlayedMatch],
    played: PlayedMatchSnapshot,
    permutation: tuple[int, ...],
) -> _Candidate:
    ordered_names = sorted(roster)
    name_to_seat = dict(zip(ordered_names, permutation, strict=True))
    game_numbers = _game_numbers_for_matches(name_to_seat, matches)
    week_differences: list[int] = []
    for match, game_no in zip(
        sorted(matches, key=lambda item: item.sort_key), game_numbers, strict=True
    ):
        scheduled_week = (game_no - 1) // 6 + 1
        week_differences.append(scheduled_week - played.week_for(match))

    inversions = sum(
        game_numbers[left] > game_numbers[right]
        for left in range(len(game_numbers))
        for right in range(left + 1, len(game_numbers))
    )
    descents = sum(
        left > right for left, right in zip(game_numbers, game_numbers[1:])
    )
    on_time = sum(difference == 0 for difference in week_differences)
    total_distance = sum(abs(difference) for difference in week_differences)
    far_distance = sum(
        max(0, abs(difference) - 1) for difference in week_differences
    )
    prefix_distance = sum(
        abs(game_no - chronological_position)
        for chronological_position, game_no in enumerate(game_numbers, 1)
    )
    primary_score = (
        -on_time,
        total_distance,
        far_distance,
        inversions,
        descents,
        prefix_distance,
    )
    return _Candidate(
        primary_score=primary_score,
        tie_break=tuple(name_to_seat[name] for name in ordered_names),
        players={seat: name for name, seat in name_to_seat.items()},
        game_numbers=game_numbers,
    )


def infer_seats(
    division: str,
    played: PlayedMatchSnapshot,
    standings: Snapshot,
) -> SeatInference:
    """Infer the most schedule-consistent seat mapping for a division.

    Candidate mappings first maximize recaps placed in their actual schedule
    week.  Remaining ties minimize week distance and deviations from the
    canonical play order.  A final alphabetical tie-break makes the result
    deterministic without presenting it as a confirmed league assignment.
    """
    roster = [row.name for row in standings.for_division(division)]
    if len(roster) != 6:
        raise ValueError(f"{division} has {len(roster)} players; the grid requires 6")
    matches = played.for_division(division)
    recap_names = {
        name
        for match in matches
        for name in (match.player_a, match.player_b)
    }
    unknown = recap_names - set(roster)
    if unknown:
        raise ValueError(f"recap players missing from {division} roster: {unknown}")

    candidates = [
        _candidate(roster, matches, played, permutation)
        for permutation in itertools.permutations(range(1, 7))
    ]
    candidates.sort(key=lambda candidate: candidate.sort_key)
    best = candidates[0]
    equivalent = sum(
        candidate.primary_score == best.primary_score for candidate in candidates
    )
    score = best.primary_score
    return SeatInference(
        division=division,
        players=best.players,
        on_time_matches=-score[0],
        total_week_distance=score[1],
        far_week_distance=score[2],
        order_inversions=score[3],
        order_descents=score[4],
        prefix_distance=score[5],
        equivalent_candidates=equivalent,
    )


def build_division_schedule_status(
    division: str,
    played: PlayedMatchSnapshot,
    standings: Snapshot,
    inference: SeatInference | None = None,
) -> DivisionScheduleStatus:
    inference = inference or infer_seats(division, played, standings)
    name_to_seat = {name: seat for seat, name in inference.players.items()}
    matches = played.for_division(division)
    game_numbers = _game_numbers_for_matches(name_to_seat, matches)
    matched = {
        game_no: match
        for game_no, match in zip(
            game_numbers,
            sorted(matches, key=lambda item: item.sort_key),
            strict=True,
        )
    }

    statuses: list[ScheduledGameStatus] = []
    for game in _all_games():
        player_a = inference.players[game.a]
        player_b = inference.players[game.b]
        match = matched.get(game.game_no)
        if match is None:
            statuses.append(ScheduledGameStatus(
                game=game,
                player_a=player_a,
                player_b=player_b,
                state="remaining",
            ))
            continue

        actual_week = played.week_for(match)
        if match.player_a == player_a:
            legs_a, legs_b = match.legs_a, match.legs_b
        else:
            legs_a, legs_b = match.legs_b, match.legs_a
        if match.sets_a == match.sets_b:
            state: ScheduleState = "incomplete"
        elif actual_week < game.week:
            state = "played_early"
        elif actual_week > game.week:
            state = "played_late"
        else:
            state = "played"
        statuses.append(ScheduledGameStatus(
            game=game,
            player_a=player_a,
            player_b=player_b,
            state=state,
            match=match,
            actual_week=actual_week,
            legs_a=legs_a,
            legs_b=legs_b,
        ))
    return DivisionScheduleStatus(
        division=division,
        inference=inference,
        games=statuses,
    )


def report_dict(status: DivisionScheduleStatus) -> dict:
    """JSON-ready audit record for one division."""
    return {
        "division": status.division,
        "seat_mapping": {
            str(seat): name for seat, name in sorted(status.inference.players.items())
        },
        "mapping_basis": status.inference.basis_note,
        "mapping_metrics": {
            "on_time_matches": status.inference.on_time_matches,
            "total_week_distance": status.inference.total_week_distance,
            "equivalent_candidates": status.inference.equivalent_candidates,
        },
        "counts": status.counts(),
        "games": [
            {
                "game_no": item.game.game_no,
                "scheduled_week": item.game.week,
                "slot": item.game.slot,
                "numeric_matchup": item.game.matchup,
                "player_a": item.player_a,
                "player_b": item.player_b,
                "state": item.state,
                "score": item.score or None,
                "actual_week": item.actual_week,
                "played_on": item.match.played_on if item.match else None,
                "source_match_id": (
                    item.match.source_match_id if item.match else None
                ),
            }
            for item in status.games
        ],
    }
