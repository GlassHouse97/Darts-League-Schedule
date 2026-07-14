"""Standings layer: live DartConnect data, kept as a local JSON snapshot.

The DartConnect standings page is a JS-rendered (Vue/Inertia) app behind a
Cloudflare challenge, so a plain `requests.get` returns a stub. The real data
is embedded in the initial HTML as JSON: the `<div data-page="...">` attribute
holds the full Inertia payload, and `props.competitors` is the standings table
for every division in the league.

To refresh the snapshot: open the standings URL in a real browser, run

    JSON.parse(document.querySelector('[data-page]').getAttribute('data-page'))
        .props.competitors

in the console, and update data/standings_snapshot.json (see that file for the
record shape). Field mapping from DartConnect:

    league_points -> pts        (1 point per set/match win)
    matches       -> matches    win/loss -> sets W-L (match = 1 set, best of 3 legs)
    leg_wins      -> leg_wins   leg_count -> total legs played
    leg diff      =  leg_wins - (leg_count - leg_wins)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

_SNAPSHOT = Path(__file__).resolve().parent / "data" / "standings_snapshot.json"

UNRANKED = 9999  # DartConnect's rank for players with no matches yet


@dataclass(frozen=True)
class PlayerStanding:
    division: str
    rank: int
    name: str
    pts: int
    matches: int
    wins: int          # match/set wins
    losses: int
    leg_wins: int
    leg_count: int
    mpr: str

    @property
    def leg_losses(self) -> int:
        return self.leg_count - self.leg_wins

    @property
    def leg_diff(self) -> int:
        return self.leg_wins - self.leg_losses

    @property
    def rank_display(self) -> str:
        return "-" if self.rank == UNRANKED else str(self.rank)


@dataclass(frozen=True)
class Snapshot:
    league: str
    season: str
    fetched: str
    source: str
    players: list[PlayerStanding]

    def divisions(self) -> list[str]:
        seen: list[str] = []
        for p in self.players:
            if p.division not in seen:
                seen.append(p.division)
        return seen

    def for_division(self, division: str) -> list[PlayerStanding]:
        rows = [p for p in self.players if p.division == division]
        return sorted(rows, key=lambda p: p.rank)


def load_snapshot(path: Path | None = None) -> Snapshot:
    raw = json.loads((path or _SNAPSHOT).read_text(encoding="utf-8"))
    players = [
        PlayerStanding(
            division=r["division"], rank=r["rank"], name=r["name"],
            pts=r["pts"], matches=r["matches"], wins=r["wins"],
            losses=r["losses"], leg_wins=r["leg_wins"],
            leg_count=r["leg_count"], mpr=r["mpr"],
        )
        for r in raw["players"]
    ]
    return Snapshot(
        league=raw["league"], season=raw["season"], fetched=raw["fetched"],
        source=raw["source"], players=players,
    )


if __name__ == "__main__":
    snap = load_snapshot()
    print(f"{snap.league} - {snap.season} (fetched {snap.fetched})")
    for div in snap.divisions():
        rows = snap.for_division(div)
        print(f"\n{div} ({len(rows)} players)")
        for p in rows:
            print(
                f"  {p.rank_display:>2}. {p.name:<24} pts {p.pts}  "
                f"sets {p.wins}-{p.losses}  legs {p.leg_wins}-{p.leg_losses}  "
                f"diff {p.leg_diff:+d}"
            )
