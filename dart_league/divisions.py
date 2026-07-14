"""Name layer: map seat numbers 1-6 to real players, per division.

Divisions are built automatically from the DartConnect standings snapshot:
every division with exactly six players becomes schedulable, with seat
numbers defaulting to current standings order (1 = leader). The league
assigns real numbers later -- when that happens, add the division to
SEAT_OVERRIDES below; that is the *only* edit needed. The grid in
schedule.py stays untouched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schedule import NUM_PLAYERS
from .standings import UNRANKED, load_snapshot


@dataclass
class Division:
    key: str                     # CLI slug, e.g. "legion-1"
    name: str                    # e.g. "Legion 1"
    season: str                  # free text shown on the printout
    # seat number (1-6) -> player name
    players: dict[int, str] = field(default_factory=dict)
    standings_url: str = ""

    def name_for(self, seat: int) -> str:
        return self.players.get(seat, f"Player {seat}")


# ---------------------------------------------------------------------------
# Manual seat assignments. Once the league hands out real player numbers for
# a division, record them here: {"division-key": {seat_number: "Name, Exactly
# As In The Snapshot", ...}}. Any division listed here uses these seats
# verbatim; everything else defaults to standings order.
# ---------------------------------------------------------------------------
SEAT_OVERRIDES: dict[str, dict[int, str]] = {
    # League-assigned numbers confirmed by the Legion 1 schedule.
    "legion-1": {
        1: "Laport, Shari",
        2: "Aiello, Erika",
        3: "Macedonia, Phillip",
        4: "Winkler, Dennis",
        5: "Ilson, Sadie",
        6: "Delgado, Chris",
    },
}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _build_divisions() -> dict[str, Division]:
    snap = load_snapshot()
    divisions: dict[str, Division] = {}
    for div_name in snap.divisions():
        rows = snap.for_division(div_name)
        if len(rows) != NUM_PLAYERS:
            # e.g. Cork and Bull Premier (11 players) doesn't fit the 6-seat
            # grid; it still shows up in standings.py, just not here.
            continue
        key = _slug(div_name)
        seats = SEAT_OVERRIDES.get(key)
        if seats is None:
            # Default: seat = current standings position (unranked players
            # sink to the bottom, matching DartConnect's display order).
            ranked = sorted(rows, key=lambda p: p.rank)
            seats = {i + 1: p.name for i, p in enumerate(ranked)}
        divisions[key] = Division(
            key=key,
            name=div_name,
            season=f"{snap.league} — {snap.season}",
            players=seats,
            standings_url=snap.source,
        )
    return divisions


DIVISIONS: dict[str, Division] = _build_divisions()

DEFAULT_DIVISION = "legion-1"


def get_division(key: str | None = None) -> Division:
    return DIVISIONS[key or DEFAULT_DIVISION]


if __name__ == "__main__":
    for key, div in DIVISIONS.items():
        print(f"{key}: {div.name}")
        for seat in range(1, NUM_PLAYERS + 1):
            print(f"   {seat}. {div.name_for(seat)}")
