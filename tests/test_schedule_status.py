from collections import Counter
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader

from dart_league.played_matches import (
    PlayedMatch,
    PlayedMatchSnapshot,
    load_played_snapshot,
)
from dart_league.schedule import build_schedule
from dart_league.schedule_plan import build_schedule_plan, season_completion_issues
from dart_league.schedule_status import (
    SeatInference,
    build_division_schedule_status,
    infer_seats,
)
from dart_league.schedule_status_pdf import render_schedule_status_pdf
from dart_league.standings import PlayerStanding, Snapshot, load_snapshot


NAMES = {
    1: "Alpha, Anne",
    2: "Bravo, Ben",
    3: "Charlie, Chris",
    4: "Delta, Dee",
    5: "Echo, Eli",
    6: "Foxtrot, Fran",
}


def _standings() -> Snapshot:
    return Snapshot(
        league="Test League",
        season="Test Season",
        fetched="2026-07-14",
        source="test",
        players=[
            PlayerStanding(
                division="Test Division",
                rank=seat,
                name=name,
                pts=0,
                matches=0,
                wins=0,
                losses=0,
                leg_wins=0,
                leg_count=0,
                mpr="-",
            )
            for seat, name in NAMES.items()
        ],
    )


def _match(game_no, played_on, start_time, *, tied=False):
    games = [game for week in build_schedule() for game in week.games]
    game = games[game_no - 1]
    return PlayedMatch(
        division="Test Division",
        played_on=played_on,
        start_time=start_time,
        player_a=NAMES[game.a],
        player_b=NAMES[game.b],
        sets_a=1,
        sets_b=1 if tied else 0,
        legs_a=1 if tied else 2,
        legs_b=1 if tied else 0,
        source_match_id=f"match-{game_no}-{played_on}",
        recap_url="https://example.test/recap",
    )


class ScheduleStatusTests(unittest.TestCase):
    def test_inference_recovers_a_perfect_first_two_weeks(self):
        games = [game for week in build_schedule() for game in week.games]
        matches = []
        for index, game in enumerate(games[:12]):
            day = "2026-07-06" if game.week == 1 else "2026-07-13"
            matches.append(
                _match(game.game_no, day, f"7:{(index % 6) * 10:02d} PM")
            )
        played = PlayedMatchSnapshot(
            league="Test League",
            season="Test Season",
            fetched="2026-07-14",
            source="test",
            week_one_start="2026-07-06",
            matches=matches,
        )
        inference = infer_seats("Test Division", played, _standings())
        self.assertEqual(inference.players, NAMES)
        self.assertEqual(inference.on_time_matches, 12)

    def test_classifies_early_late_incomplete_and_remaining(self):
        played = PlayedMatchSnapshot(
            league="Test League",
            season="Test Season",
            fetched="2026-07-14",
            source="test",
            week_one_start="2026-07-06",
            matches=[
                _match(1, "2026-07-06", "7:00 PM"),
                _match(4, "2026-07-06", "7:15 PM", tied=True),
                _match(7, "2026-07-06", "7:30 PM"),
                _match(2, "2026-07-13", "7:00 PM"),
                _match(22, "2026-07-13", "7:30 PM"),
            ],
        )
        inference = SeatInference(
            division="Test Division",
            players=NAMES,
            on_time_matches=1,
            total_week_distance=0,
            far_week_distance=0,
            order_inversions=0,
            order_descents=0,
            prefix_distance=0,
            equivalent_candidates=1,
        )
        status = build_division_schedule_status(
            "Test Division", played, _standings(), inference
        )
        by_game = {item.game.game_no: item for item in status.games}
        self.assertEqual(by_game[1].state, "played")
        self.assertEqual(by_game[2].state, "played_late")
        self.assertEqual(by_game[4].state, "incomplete")
        self.assertEqual(by_game[7].state, "played_early")
        self.assertEqual(by_game[22].state, "played_early")
        self.assertEqual(by_game[3].state, "remaining")

    def test_every_six_player_recap_is_assigned_once(self):
        played = load_played_snapshot()
        standings = load_snapshot()
        assigned = 0
        divisions = 0
        for division in played.divisions():
            if len(standings.for_division(division)) != 6:
                continue
            status = build_division_schedule_status(division, played, standings)
            self.assertEqual(len(status.games), 30)
            self.assertEqual(
                sum(item.match is not None for item in status.games),
                len(played.for_division(division)),
            )
            assigned += sum(item.match is not None for item in status.games)
            divisions += 1
        self.assertEqual(divisions, 12)
        self.assertEqual(assigned, 112)

    def test_future_plan_assigns_every_unfinished_game_once(self):
        played = load_played_snapshot()
        standings = load_snapshot()
        for division in played.divisions():
            if len(standings.for_division(division)) != 6:
                continue
            status = build_division_schedule_status(division, played, standings)
            plan = build_schedule_plan(status)
            needed = {
                item.game.game_no
                for item in status.games
                if item.state in ("remaining", "incomplete")
            }
            planned = []
            for week in plan.future_weeks:
                planned.extend(
                    item.game.game_no
                    for item in week.original_rows
                    if item.state == "remaining"
                )
                planned.extend(
                    addition.item.game.game_no for addition in week.additions
                )
                for seat, count in week.player_counts.items():
                    self.assertLessEqual(count, plan.player_limits[seat])
                pairs = Counter(
                    frozenset((item.game.a, item.game.b))
                    for item in week.original_rows
                    if item.state == "remaining"
                )
                pairs.update(
                    frozenset((addition.item.game.a, addition.item.game.b))
                    for addition in week.additions
                )
                self.assertTrue(all(count == 1 for count in pairs.values()))
            self.assertEqual(len(planned), len(set(planned)))
            self.assertEqual(set(planned), needed)
            self.assertEqual(season_completion_issues(plan), [])

    def test_early_games_are_listed_in_actual_week(self):
        played = load_played_snapshot()
        standings = load_snapshot()
        status = build_division_schedule_status("Cork and Bull 2", played, standings)
        plan = build_schedule_plan(status)
        early = [item for item in status.games if item.state == "played_early"]
        self.assertTrue(early)
        for item in early:
            self.assertIn(item, plan.actual_weeks[item.actual_week])

    def test_incomplete_game_is_shown_then_rescheduled_with_plus(self):
        played = load_played_snapshot()
        standings = load_snapshot()
        status = build_division_schedule_status("Cue Bar 7", played, standings)
        plan = build_schedule_plan(status)
        incomplete = next(item for item in status.games if item.state == "incomplete")
        self.assertIn(incomplete, plan.actual_weeks[incomplete.actual_week])
        additions = [
            addition
            for week in plan.future_weeks
            for addition in week.additions
        ]
        self.assertIn(incomplete, [addition.item for addition in additions])

    def test_combined_pdf_renders(self):
        played = load_played_snapshot()
        standings = load_snapshot()
        status = build_division_schedule_status("Cue Bar 1", played, standings)
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "cue-bar-1-status.pdf"
            render_schedule_status_pdf(status, standings, output)
            self.assertTrue(output.exists())
            self.assertGreater(output.stat().st_size, 1000)
            text = "\n".join(page.extract_text() or "" for page in PdfReader(output).pages)
            self.assertIn("Piet V. def. Andy D. 3-2", text)
            self.assertIn("WEEK 1 - AS PLAYED", text)
            self.assertIn("ORIGINAL SCHEDULE + MAKE-UPS", text)
            self.assertIn("Added in Week", text)
            self.assertIn("END-OF-SEASON CHECK PASSED", text)


if __name__ == "__main__":
    unittest.main()
