import unittest

from dart_league.divisions import get_division
from dart_league.results import MatchResult, ResultLedger, load_results, standings_from_results
from dart_league.standings import load_snapshot


class ResultTests(unittest.TestCase):
    def test_rejects_invalid_best_of_three_score(self):
        with self.assertRaises(ValueError):
            MatchResult(game_no=1, legs_a=1, legs_b=0)
        with self.assertRaises(ValueError):
            MatchResult(game_no=1, legs_a=2, legs_b=2)

    def test_legion_ledger_matches_saved_snapshot(self):
        division = get_division("legion-1")
        ledger = load_results("legion-1")
        rows = standings_from_results(division, ledger)
        actual = {
            row.name: (row.wins, row.losses, row.leg_wins, row.leg_losses)
            for row in rows
        }
        expected = {
            row.name: (row.wins, row.losses, row.leg_wins, row.leg_losses)
            for row in load_snapshot().for_division("Legion 1")
        }
        self.assertEqual(actual, expected)

    def test_snapshot_delta_adds_only_local_games(self):
        division = get_division("legion-1")
        snapshot = load_snapshot()
        ledger = ResultLedger(
            division="legion-1",
            mode="snapshot_delta",
            results=[MatchResult(game_no=2, legs_a=2, legs_b=0)],
        )
        rows = standings_from_results(division, ledger, snapshot)
        dennis = next(row for row in rows if row.name == "Winkler, Dennis")
        sadie = next(row for row in rows if row.name == "Ilson, Sadie")
        self.assertEqual((dennis.wins, dennis.losses), (5, 0))
        self.assertEqual((sadie.wins, sadie.losses), (1, 2))


if __name__ == "__main__":
    unittest.main()
