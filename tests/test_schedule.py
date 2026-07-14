import unittest

from dart_league.schedule import PAIRINGS, games_per_player_per_week, validate_grid


class ScheduleTests(unittest.TestCase):
    def test_canonical_grid_is_unchanged(self):
        self.assertEqual(
            PAIRINGS,
            [
                (3, 2), (4, 5), (1, 6),
                (5, 6), (1, 2), (3, 4),
                (1, 4), (5, 3), (6, 2),
                (6, 3), (2, 4), (5, 1),
                (2, 5), (3, 1), (4, 6),
            ],
        )
        validate_grid()

    def test_base_schedule_is_two_games_per_player_per_week(self):
        counts = games_per_player_per_week()
        self.assertTrue(
            all(value == 2 for week in counts.values() for value in week.values())
        )


if __name__ == "__main__":
    unittest.main()
