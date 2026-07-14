import tempfile
import unittest
from pathlib import Path

from dart_league.played_matches import (
    load_played_snapshot,
    snapshot_from_browser_cards,
    validation_issues,
)
from dart_league.played_pdf import render_played_results_pdf


class PlayedMatchTests(unittest.TestCase):
    def test_live_snapshot_contains_every_non_legion_division(self):
        snapshot = load_played_snapshot()
        self.assertEqual(len(snapshot.matches), 136)
        self.assertEqual(len(snapshot.divisions()), 13)
        self.assertNotIn("Legion 1", snapshot.divisions())
        self.assertIn("Cork and Bull Premier", snapshot.divisions())

    def test_actual_dates_map_to_league_weeks(self):
        snapshot = load_played_snapshot()
        week_one = next(
            match for match in snapshot.matches if match.played_on == "2026-07-09"
        )
        week_two = next(
            match for match in snapshot.matches if match.played_on == "2026-07-14"
        )
        self.assertEqual(snapshot.week_for(week_one), 1)
        self.assertEqual(snapshot.week_for(week_two), 2)

    def test_browser_card_import_uses_recap_leg_score(self):
        card = {
            "division": "  Test   Division ",
            "recap_date": "Mon, 13-Jul-2026",
            "start_time": "10:25 PM",
            "player_a": "Player, One",
            "player_b": "Player, Two",
            "sets_a": 0,
            "sets_b": 1,
            "legs_a": 1,
            "legs_b": 3,
            "match_id": "abc123",
            "url": "https://recap.example/abc123",
        }
        imported = snapshot_from_browser_cards([card])
        match = imported.matches[0]
        self.assertEqual(match.division, "Test Division")
        self.assertEqual(match.score, "1 - 3")

    def test_validation_only_flags_known_premier_discrepancy(self):
        issues = validation_issues(load_played_snapshot())
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["division"], "Cork and Bull Premier")
        self.assertEqual(issues[0]["player"], "Astromovich, Alex")

    def test_results_only_pdf_renders(self):
        snapshot = load_played_snapshot()
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "cue-bar-1.pdf"
            render_played_results_pdf("Cue Bar 1", snapshot, output)
            self.assertTrue(output.exists())
            self.assertGreater(output.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
