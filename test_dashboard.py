import runpy
from unittest.mock import patch
from datetime import datetime
import unittest

with patch.dict("os.environ", {"LOCALAPPDATA": "."}):
    viewer = runpy.run_path("live-status.py")


class Dashboard(unittest.TestCase):
    def screen(self, *messages):
        rows = viewer["parse"](["2026-12-13T10:02:00 " + m for m in messages])
        self.assertEqual(len(rows), 1)
        return viewer["render"](rows, datetime(2026, 12, 13, 10, 2), 90, 24)

    def test_infinity(self):
        screen = self.screen("Starting check", "ET00526306 Infinity Vision 3D 1 Salem shows",
            'Matches [{"rox":true,"iv":true,"time":"04:00 AM","bookable":true}]',
            "Slack 200 accepted", "Exit 0")
        self.assertIn("BOOK NOW  04:00 AM", screen)
        self.assertIn("Slack x1", screen)

    def test_failure(self):
        screen = self.screen("Starting check", "HTTP 403", "BookMyShow paused for 1800 seconds", "Exit 1")
        self.assertIn("PAUSED", screen)
        self.assertIn("Awaiting full scan", screen)

    def test_other_venue(self):
        screen = self.screen("Starting check", "ET00526306 Infinity Vision 3D 1 Salem shows",
            'Matches [{"rox":false,"iv":true,"venue":"INOX","time":"07:00 AM","bookable":false}]',
            "Exit 0")
        self.assertIn("Screen 4", screen)
        self.assertIn("INOX 07:00 AM", screen)
