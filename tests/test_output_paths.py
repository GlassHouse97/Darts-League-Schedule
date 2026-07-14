import unittest

from dart_league.output_paths import (
    FINISHED_SCHEDULES_DIR,
    PROJECT_ROOT,
    SCHEDULE_SUMMARY_PATH,
    results_pdf_path,
    schedule_pdf_path,
)


class OutputPathTests(unittest.TestCase):
    def test_finished_schedules_is_top_level(self):
        self.assertEqual(FINISHED_SCHEDULES_DIR.parent, PROJECT_ROOT)
        self.assertEqual(FINISHED_SCHEDULES_DIR.name, "Finished Schedules")

    def test_schedule_files_use_readable_division_names(self):
        self.assertEqual(
            schedule_pdf_path("Cue Bar 1").name,
            "Cue Bar 1 Schedule.pdf",
        )
        self.assertEqual(
            results_pdf_path("Cork and Bull Premier").name,
            "Cork and Bull Premier Results.pdf",
        )
        self.assertEqual(SCHEDULE_SUMMARY_PATH.name, "Schedule Summary.json")


if __name__ == "__main__":
    unittest.main()
