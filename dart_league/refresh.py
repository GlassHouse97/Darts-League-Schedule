"""Optional Playwright refresh for DartConnect standings and match results.

The ordinary schedule/result workflow only needs ReportLab.  This module is
an optional browser-assisted importer because DartConnect is JavaScript-heavy
and protected by Cloudflare.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from .divisions import get_division
from .results import MatchResult, ResultLedger, load_results, save_results
from .schedule import build_schedule
from .standings import load_snapshot

_DATA_DIR = Path(__file__).resolve().parent / "data"
_STANDINGS_URL = "https://tv.dartconnect.com/league/LIEPDSL/23794/standings"
_MATCHES_URL = "https://tv.dartconnect.com/league/LIEPDSL/matches/23794"


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Browser refresh is optional. Install it with:\n"
            "  .venv\\Scripts\\python.exe -m pip install -r requirements-browser.txt\n"
            "  .venv\\Scripts\\python.exe -m playwright install chromium"
        ) from exc
    return sync_playwright


def _standings_payload(page) -> dict:
    competitors = page.evaluate(
        """() => JSON.parse(
            document.querySelector('[data-page]').getAttribute('data-page')
        ).props.competitors"""
    )
    players = []
    for row in competitors:
        players.append(
            {
                "division": row["division"],
                "rank": int(row["rank"]),
                "name": row["team_name"],
                "pts": int(row["league_points"]),
                "matches": int(row["matches"]),
                "wins": int(row["win"]),
                "losses": int(row["loss"]),
                "leg_wins": int(row["leg_wins"]),
                "leg_count": int(row["leg_count"]),
                "mpr": str(row.get("mpr", "-")),
            }
        )
    current = load_snapshot()
    return {
        "source": _STANDINGS_URL,
        "league": current.league,
        "season": current.season,
        "fetched": date.today().isoformat(),
        "note": "Extracted from DartConnect's embedded Inertia data-page JSON.",
        "players": players,
    }


def refresh_standings(page, target: Path | None = None) -> Path:
    page.goto(_STANDINGS_URL, wait_until="domcontentloaded")
    page.wait_for_selector("[data-page]")
    payload = _standings_payload(page)
    output = target or _DATA_DIR / "standings_snapshot.json"
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return output


def _match_cards(page, division_name: str) -> list[dict]:
    return page.evaluate(
        r"""(divisionName) => {
            const heading = [...document.querySelectorAll('div')].find(
                el => el.children.length === 0 && el.textContent.trim() === divisionName
            );
            if (!heading) return [];
            const section = heading.parentElement;
            const cards = [];
            for (const anchor of section.querySelectorAll(
                'a[href*="recap.dartconnect.com/matches/"]'
            )) {
                const dateBlock = anchor.parentElement.parentElement;
                const dateText = dateBlock.children[0]?.textContent.trim() || '';
                const left = anchor.children[0];
                const score = anchor.children[1];
                const right = anchor.children[2];
                const playerA = left?.querySelector('span.truncate')?.textContent.trim();
                const playerB = right?.querySelector('span.truncate')?.textContent.trim();
                const scoreParts = (score?.textContent || '').match(/(\d+)\s*-\s*(\d+)/);
                if (playerA && playerB && scoreParts) {
                    cards.push({
                        date_text: dateText,
                        player_a: playerA,
                        player_b: playerB,
                        sets_a: Number(scoreParts[1]),
                        sets_b: Number(scoreParts[2]),
                        url: anchor.href,
                        match_id: anchor.href.split('/').pop(),
                    });
                }
            }
            return cards;
        }""",
        division_name,
    )


def _recap_detail(page, url: str) -> dict:
    page.goto(url, wait_until="domcontentloaded")
    detail = page.evaluate(
        r"""() => {
            const tables = [...document.querySelectorAll('table')];
            const summary = tables.find(t => {
                const text = t.textContent;
                return text.includes('Opponents') && text.includes('Legs') &&
                    text.includes("All '01 Games");
            });
            if (!summary) throw new Error('match summary table not found');
            const rows = [...summary.querySelectorAll('tr')]
                .map(row => [...row.querySelectorAll('th,td')]
                    .map(cell => cell.textContent.trim()));
            const playerRows = rows.filter(row => row.length > 6 &&
                /^\d+$/.test(row[4] || '') && /^\d+$/.test(row[5] || ''));
            if (playerRows.length < 2) throw new Error('player leg totals not found');
            let playedOn = '';
            let start = '';
            for (const row of tables[0].querySelectorAll('tr')) {
                const cells = [...row.querySelectorAll('th,td')]
                    .map(cell => cell.textContent.trim());
                const dateAt = cells.indexOf('Date:');
                const startAt = cells.indexOf('Start:');
                if (dateAt >= 0) playedOn = cells[dateAt + 1] || playedOn;
                if (startAt >= 0) start = cells[startAt + 1] || start;
            }
            return {
                legs_a: Number(playerRows[0][5]),
                legs_b: Number(playerRows[1][5]),
                recap_date: playedOn,
                start_time: start,
            };
        }"""
    )
    return detail


def _iso_date(card: dict, season_year: int) -> str:
    raw = card.get("recap_date")
    if raw:
        return datetime.strptime(raw, "%a, %d-%b-%Y").date().isoformat()
    return datetime.strptime(
        f"{card['date_text']} {season_year}", "%a, %d %b %Y"
    ).date().isoformat()


def _schedule_games_by_pair() -> dict[frozenset[int], list[int]]:
    result: dict[frozenset[int], list[int]] = defaultdict(list)
    for week in build_schedule():
        for game in week.games:
            result[frozenset((game.a, game.b))].append(game.game_no)
    return result


def _cards_to_results(cards: list[dict], division) -> list[MatchResult]:
    seat_for = {name: seat for seat, name in division.players.items()}
    season_year = int(division.season.rsplit(" ", 1)[-1])
    by_pair: dict[frozenset[int], list[dict]] = defaultdict(list)
    for card in cards:
        try:
            card["seat_a"] = seat_for[card["player_a"]]
            card["seat_b"] = seat_for[card["player_b"]]
        except KeyError as exc:
            raise ValueError(
                f"DartConnect player is not in the seat map: {exc.args[0]}"
            ) from exc
        card["played_on"] = _iso_date(card, season_year)
        by_pair[frozenset((card["seat_a"], card["seat_b"]))].append(card)

    schedule_pairs = _schedule_games_by_pair()
    imported: list[MatchResult] = []

    def played_order(card: dict) -> tuple[str, int]:
        raw_time = card.get("start_time") or ""
        if not raw_time:
            minutes = 0
        else:
            parsed = datetime.strptime(raw_time, "%I:%M %p")
            minutes = parsed.hour * 60 + parsed.minute
        return card["played_on"], minutes

    for pair, pair_cards in by_pair.items():
        pair_cards.sort(key=played_order)
        game_numbers = schedule_pairs[pair]
        if len(pair_cards) > len(game_numbers):
            raise ValueError(f"more than two results found for seats {sorted(pair)}")
        for game_no, card in zip(game_numbers, pair_cards):
            game = next(
                g for week in build_schedule() for g in week.games
                if g.game_no == game_no
            )
            legs_by_seat = {
                card["seat_a"]: card["legs_a"],
                card["seat_b"]: card["legs_b"],
            }
            imported.append(
                MatchResult(
                    game_no=game_no,
                    legs_a=legs_by_seat[game.a],
                    legs_b=legs_by_seat[game.b],
                    played_on=card["played_on"],
                    source="dartconnect",
                    source_match_id=card["match_id"],
                )
            )
    return sorted(imported, key=lambda result: result.game_no)


def _merge_imported(
    existing: ResultLedger, imported: list[MatchResult]
) -> ResultLedger:
    old_by_source = {
        result.source_match_id: result
        for result in existing.results
        if result.source_match_id
    }
    preserved_local = {
        result.game_no: result for result in existing.results
        if result.source != "dartconnect"
    }
    merged: list[MatchResult] = []
    for result in imported:
        if result.game_no in preserved_local:
            merged.append(preserved_local.pop(result.game_no))
            continue
        old = old_by_source.get(result.source_match_id)
        if old:
            result = MatchResult(
                game_no=result.game_no,
                legs_a=result.legs_a,
                legs_b=result.legs_b,
                played_on=result.played_on,
                played_week=old.played_week,
                played_slot=old.played_slot,
                source=result.source,
                source_match_id=result.source_match_id,
                notes=old.notes,
            )
        merged.append(result)
    merged.extend(preserved_local.values())
    return ResultLedger(
        division=existing.division,
        mode="full",
        snapshot_fetched=date.today().isoformat(),
        updated=date.today().isoformat(),
        results=sorted(merged, key=lambda result: result.game_no),
    )


def refresh_results(page, division_key: str) -> Path:
    division = get_division(division_key)
    page.goto(_MATCHES_URL, wait_until="domcontentloaded")
    loading = page.get_by_text("Loading matches...", exact=True)
    if loading.count() == 1:
        loading.wait_for(state="hidden", timeout=60_000)
    cards = _match_cards(page, division.name)
    if not cards:
        raise RuntimeError(f"no published matches found for {division.name}")
    for card in cards:
        card.update(_recap_detail(page, card["url"]))
    imported = _cards_to_results(cards, division)
    ledger = _merge_imported(load_results(division_key, default_mode="full"), imported)
    return save_results(ledger)


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh DartConnect data in a browser")
    parser.add_argument("--division", default="legion-1")
    parser.add_argument("--standings", action="store_true")
    parser.add_argument("--results", action="store_true")
    parser.add_argument("--headful", action="store_true", help="show the browser")
    args = parser.parse_args()
    do_standings = args.standings or not (args.standings or args.results)
    do_results = args.results or not (args.standings or args.results)

    sync_playwright = _playwright()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not args.headful)
        page = browser.new_page()
        if do_standings:
            print(f"Wrote {refresh_standings(page)}")
        if do_results:
            print(f"Wrote {refresh_results(page, args.division)}")
        browser.close()


if __name__ == "__main__":
    main()
