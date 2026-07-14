import unittest

from dart_league.reschedule import PlayerConstraint, find_makeup_slots
from dart_league.results import load_results


class RescheduleTests(unittest.TestCase):
    def setUp(self):
        self.ledger = load_results("legion-1")

    def test_prefers_vacancy_created_by_early_game(self):
        candidates = find_makeup_slots(3, self.ledger, weeks=[3])
        self.assertEqual((candidates[0].week, candidates[0].slot), (3, 2))
        self.assertEqual(candidates[0].kind, "vacancy")

    def test_latest_slot_moves_shari_candidate_to_week_four(self):
        candidates = find_makeup_slots(
            3,
            self.ledger,
            weeks=[3, 4, 5],
            constraints={1: PlayerConstraint(max_games=2, latest_slot=5)},
        )
        self.assertEqual((candidates[0].week, candidates[0].slot), (4, 4))
        self.assertEqual(candidates[0].kind, "vacancy")

    def test_two_game_limit_for_both_players_blocks_makeup(self):
        candidates = find_makeup_slots(
            3,
            self.ledger,
            weeks=[3, 4, 5],
            constraints={
                1: PlayerConstraint(max_games=2),
                6: PlayerConstraint(max_games=2),
            },
        )
        self.assertEqual(candidates, [])


if __name__ == "__main__":
    unittest.main()
