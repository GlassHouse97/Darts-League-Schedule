"""Number layer: the fixed round-robin grid and the 30-game schedule.

This module knows *nothing* about real players. It works purely with the
seat numbers 1-6. Names are a separate, swappable layer (see divisions.py),
so the same grid drives every division in the league.

The canonical grid (read left-to-right, top-to-bottom):

    3-2  4-5  1-6
    5-6  1-2  3-4
    1-4  5-3  6-2
    6-3  2-4  5-1
    2-5  3-1  4-6

That is 15 pairings -- exactly one for each unordered pair of six players
(6 choose 2 = 15). Six games are played per week; when the list runs out it
loops back to the top, so after 30 games everyone has played everyone twice.
"""

from __future__ import annotations

from dataclasses import dataclass

# The 15 pairings in reading order. The tuple order (a, b) is preserved exactly
# as written on the grid so the printout can show the "original numeric
# matchup" the league uses.
PAIRINGS: list[tuple[int, int]] = [
    (3, 2), (4, 5), (1, 6),
    (5, 6), (1, 2), (3, 4),
    (1, 4), (5, 3), (6, 2),
    (6, 3), (2, 4), (5, 1),
    (2, 5), (3, 1), (4, 6),
]

NUM_PLAYERS = 6
GAMES_PER_WEEK = 6
# Everyone plays everyone twice: 15 unique pairings * 2.
TOTAL_GAMES = len(PAIRINGS) * 2
TOTAL_WEEKS = TOTAL_GAMES // GAMES_PER_WEEK


@dataclass(frozen=True)
class Game:
    """One scheduled game."""

    game_no: int      # 1..30, sequential across the whole season
    week: int         # 1..5
    slot: int         # 1..6, position within the week
    pairing_no: int   # 1..15, which grid pairing this is (a pairing repeats)
    a: int            # seat number listed first on the grid
    b: int            # seat number listed second

    @property
    def matchup(self) -> str:
        """The original numeric matchup exactly as written on the grid."""
        return f"{self.a} - {self.b}"


@dataclass(frozen=True)
class Week:
    week: int
    games: list[Game]


def build_schedule() -> list[Week]:
    """Expand the grid into the full 30-game, 5-week season."""
    games: list[Game] = []
    for i in range(TOTAL_GAMES):
        pairing_index = i % len(PAIRINGS)
        a, b = PAIRINGS[pairing_index]
        game_no = i + 1
        week = i // GAMES_PER_WEEK + 1
        slot = i % GAMES_PER_WEEK + 1
        games.append(
            Game(
                game_no=game_no,
                week=week,
                slot=slot,
                pairing_no=pairing_index + 1,
                a=a,
                b=b,
            )
        )

    weeks: list[Week] = []
    for w in range(1, TOTAL_WEEKS + 1):
        weeks.append(Week(week=w, games=[g for g in games if g.week == w]))
    return weeks


def validate_grid() -> None:
    """Sanity check: the grid must be a complete single round-robin.

    Raises AssertionError if the hard-coded PAIRINGS ever drifts from a valid
    6-player round-robin (each of the 15 unordered pairs present exactly once,
    and every seat appearing the right number of times).
    """
    expected_pairs = {
        frozenset((i, j))
        for i in range(1, NUM_PLAYERS + 1)
        for j in range(i + 1, NUM_PLAYERS + 1)
    }
    seen = [frozenset(p) for p in PAIRINGS]

    assert len(PAIRINGS) == 15, f"expected 15 pairings, got {len(PAIRINGS)}"
    assert len(set(seen)) == 15, "a pairing is duplicated in the grid"
    assert set(seen) == expected_pairs, "grid is not a complete round-robin"

    # In a full round-robin each seat plays the other five once.
    counts = {n: 0 for n in range(1, NUM_PLAYERS + 1)}
    for a, b in PAIRINGS:
        counts[a] += 1
        counts[b] += 1
    assert all(c == NUM_PLAYERS - 1 for c in counts.values()), (
        f"uneven seat appearances: {counts}"
    )


def games_per_player_per_week() -> dict[int, dict[int, int]]:
    """How many games each seat plays each week.

    Useful for the make-up / constraint work later: the base schedule is
    perfectly balanced (every seat plays exactly twice a week), so any player
    stacking three games in a night can only come from a rescheduled make-up.
    """
    result: dict[int, dict[int, int]] = {}
    for week in build_schedule():
        counts = {n: 0 for n in range(1, NUM_PLAYERS + 1)}
        for g in week.games:
            counts[g.a] += 1
            counts[g.b] += 1
        result[week.week] = counts
    return result


if __name__ == "__main__":
    validate_grid()
    for week in build_schedule():
        print(f"Week {week.week}")
        for g in week.games:
            print(f"  Game {g.game_no:>2} (slot {g.slot}): {g.matchup}")
