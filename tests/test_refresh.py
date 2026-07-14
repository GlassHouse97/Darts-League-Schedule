import unittest

from dart_league.divisions import get_division
from dart_league.refresh import _cards_to_results


class RefreshMappingTests(unittest.TestCase):
    def test_repeated_pair_maps_oldest_match_to_first_schedule_occurrence(self):
        division = get_division("legion-1")
        cards = [
            {
                "player_a": "Laport, Shari",
                "player_b": "Winkler, Dennis",
                "recap_date": "Mon, 13-Jul-2026",
                "start_time": "8:00 PM",
                "date_text": "Mon, 13 Jul",
                "legs_a": 0,
                "legs_b": 2,
                "match_id": "second",
            },
            {
                "player_a": "Laport, Shari",
                "player_b": "Winkler, Dennis",
                "recap_date": "Mon, 06-Jul-2026",
                "start_time": "9:00 PM",
                "date_text": "Mon, 6 Jul",
                "legs_a": 0,
                "legs_b": 2,
                "match_id": "first",
            },
        ]
        results = _cards_to_results(cards, division)
        self.assertEqual([result.game_no for result in results], [7, 22])
        self.assertEqual(
            [result.source_match_id for result in results], ["first", "second"]
        )


if __name__ == "__main__":
    unittest.main()
