"""Actual DartConnect match recaps, independent of the future schedule grid."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .standings import Snapshot, load_snapshot

_DATA_PATH = Path(__file__).resolve().parent / "data" / "played_matches_snapshot.json"
MATCHES_URL = "https://tv.dartconnect.com/league/LIEPDSL/matches/23794"


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _parse_recap_date(value: str) -> date:
    return datetime.strptime(value, "%a, %d-%b-%Y").date()


def _time_minutes(value: str) -> int:
    if not value:
        return 0
    parsed = datetime.strptime(value, "%I:%M %p")
    return parsed.hour * 60 + parsed.minute


@dataclass(frozen=True)
class PlayedMatch:
    division: str
    played_on: str
    start_time: str
    player_a: str
    player_b: str
    sets_a: int
    sets_b: int
    legs_a: int
    legs_b: int
    source_match_id: str
    recap_url: str

    def __post_init__(self) -> None:
        date.fromisoformat(self.played_on)
        if min(self.sets_a, self.sets_b, self.legs_a, self.legs_b) < 0:
            raise ValueError("match scores cannot be negative")
        if not self.player_a or not self.player_b:
            raise ValueError("both player names are required")

    @property
    def score(self) -> str:
        return f"{self.legs_a} - {self.legs_b}"

    @property
    def played_date(self) -> date:
        return date.fromisoformat(self.played_on)

    @property
    def sort_key(self) -> tuple[str, int, str]:
        return self.played_on, _time_minutes(self.start_time), self.source_match_id


@dataclass(frozen=True)
class PlayedMatchSnapshot:
    league: str
    season: str
    fetched: str
    source: str
    week_one_start: str
    matches: list[PlayedMatch]

    def divisions(self) -> list[str]:
        return sorted({match.division for match in self.matches})

    def for_division(self, division: str) -> list[PlayedMatch]:
        return sorted(
            (match for match in self.matches if match.division == division),
            key=lambda match: match.sort_key,
        )

    def week_for(self, match: PlayedMatch) -> int:
        anchor = date.fromisoformat(self.week_one_start)
        return (match.played_date - anchor).days // 7 + 1

    def week_range(self, week: int) -> tuple[date, date]:
        start = date.fromisoformat(self.week_one_start) + timedelta(weeks=week - 1)
        return start, start + timedelta(days=6)


def snapshot_from_browser_cards(
    cards: list[dict], standings: Snapshot | None = None
) -> PlayedMatchSnapshot:
    if not cards:
        raise ValueError("no played matches were supplied")
    standings = standings or load_snapshot()
    matches = [
        PlayedMatch(
            division=_clean(card["division"]),
            played_on=_parse_recap_date(card["recap_date"]).isoformat(),
            start_time=_clean(card.get("start_time", "")),
            player_a=_clean(card["player_a"]),
            player_b=_clean(card["player_b"]),
            sets_a=int(card["sets_a"]),
            sets_b=int(card["sets_b"]),
            legs_a=int(card["legs_a"]),
            legs_b=int(card["legs_b"]),
            source_match_id=card["match_id"],
            recap_url=card["url"],
        )
        for card in cards
    ]
    if len({match.source_match_id for match in matches}) != len(matches):
        raise ValueError("duplicate DartConnect match IDs found")
    earliest = min(match.played_date for match in matches)
    week_one = earliest - timedelta(days=earliest.weekday())
    return PlayedMatchSnapshot(
        league=standings.league,
        season=standings.season,
        fetched=date.today().isoformat(),
        source=MATCHES_URL,
        week_one_start=week_one.isoformat(),
        matches=sorted(matches, key=lambda match: (match.division, match.sort_key)),
    )


def save_played_snapshot(
    snapshot: PlayedMatchSnapshot, path: Path | None = None
) -> Path:
    target = path or _DATA_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "league": snapshot.league,
        "season": snapshot.season,
        "fetched": snapshot.fetched,
        "source": snapshot.source,
        "week_one_start": snapshot.week_one_start,
        "matches": [asdict(match) for match in snapshot.matches],
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def load_played_snapshot(path: Path | None = None) -> PlayedMatchSnapshot:
    raw = json.loads((path or _DATA_PATH).read_text(encoding="utf-8"))
    return PlayedMatchSnapshot(
        league=raw["league"],
        season=raw["season"],
        fetched=raw["fetched"],
        source=raw["source"],
        week_one_start=raw["week_one_start"],
        matches=[PlayedMatch(**match) for match in raw["matches"]],
    )


def validation_issues(
    played: PlayedMatchSnapshot, standings: Snapshot | None = None
) -> list[dict]:
    """Compare recap match/leg totals with the saved standings aggregates."""
    standings = standings or load_snapshot()
    totals: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"matches": 0, "leg_wins": 0, "leg_count": 0}
    )
    for match in played.matches:
        for name, won, lost in (
            (match.player_a, match.legs_a, match.legs_b),
            (match.player_b, match.legs_b, match.legs_a),
        ):
            row = totals[(match.division, name)]
            row["matches"] += 1
            row["leg_wins"] += won
            row["leg_count"] += won + lost

    issues: list[dict] = []
    included = set(played.divisions())
    for row in standings.players:
        if row.division not in included:
            continue
        actual = totals.get(
            (row.division, row.name),
            {"matches": 0, "leg_wins": 0, "leg_count": 0},
        )
        expected = {
            "matches": row.matches,
            "leg_wins": row.leg_wins,
            "leg_count": row.leg_count,
        }
        if actual != expected:
            issues.append(
                {
                    "division": row.division,
                    "player": row.name,
                    "standings": expected,
                    "recaps": actual,
                }
            )
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Import actual DartConnect recaps")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cards = json.loads(args.input.read_text(encoding="utf-8"))
    snapshot = snapshot_from_browser_cards(cards)
    target = save_played_snapshot(snapshot, args.output)
    print(f"Wrote {target} ({len(snapshot.matches)} matches)")
    issues = validation_issues(snapshot)
    print(f"Standings validation issues: {len(issues)}")
    for issue in issues:
        print(
            f"  {issue['division']} - {issue['player']}: "
            f"standings={issue['standings']} recaps={issue['recaps']}"
        )


if __name__ == "__main__":
    main()
