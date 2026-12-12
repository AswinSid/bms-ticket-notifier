import unittest
from unittest.mock import patch, Mock
import main as m


def entry(time="0400", status="0", venue="ROX", premium=False):
    show = m.ShowInfo(venue, venue, "123", m.DATE, time, time, "",
                      categories=[m.CatInfo("A", "200", status)])
    return show, "ET00526306" if premium else "ET00526289", "3D", premium


class Alerts(unittest.TestCase):
    def test_morning(self):
        shows = [entry(t)[0] for t in ("0000", "0400", "0600", "1159", "1200")]
        self.assertEqual(m.filter_shows(shows, "rox", "morning", m.DATE), shows[:-1])
        self.assertEqual(m.filter_shows(shows, "", "", "20261218"), [])

    def test_earlier_and_open(self):
        state = {}
        for time, status, expected in [
                ("1000", "0", "SHOW LISTED"), ("1100", "3", None),
                ("0400", "0", "SHOW LISTED"), ("0400", "3", "BOOKING OPEN"),
                ("0400", "3", None), ("0400", "0", None)]:
            m.update(state, {"rox": [entry(time, status)]})
            self.assertEqual(len(state["pending"]), int(bool(expected)))
            if expected:
                self.assertIn(expected, state["pending"].popitem()[1]["text"])

    def test_independent_premium(self):
        state = {}
        iv = entry("0700", "3", premium=True)
        m.update(state, {"rox": [iv], "iv:ROX": [iv]})
        self.assertEqual(len(state["pending"]), 1)
        state["pending"].clear()
        m.update(state, {"rox": [entry(), iv], "iv:ROX": [iv],
                         "iv:INOX": [entry("1400", "3", "INOX", True)]})
        self.assertEqual(len(state["pending"]), 2)
        self.assertTrue(m.infinity("MS INFVSN 2D"))
        self.assertTrue(m.infinity("MS-Infinity Vsn 3d"))

    @patch("main.deliver", side_effect=[False, True])
    def test_retry(self, send):
        state = {}
        groups = {"rox": [entry()]}
        m.update(state, groups)
        self.assertTrue(m.flush(state))
        m.update(state, groups)
        self.assertFalse(m.flush(state))
        self.assertEqual(send.call_count, 2)

    @patch.dict("os.environ", {"SLACK_WEBHOOK_URL": "fake"}, clear=True)
    @patch("main.requests.post")
    def test_transport(self, post):
        post.return_value = Mock(status_code=200, text="ok")
        self.assertTrue(m.deliver("test"))
        post.return_value.status_code = 400
        self.assertFalse(m.deliver("test"))

    @patch("main.sys.argv", ["main.py"])
    @patch.dict("os.environ", {}, clear=True)
    @patch("main.collect")
    def test_missing_webhook(self, collect):
        self.assertEqual(m.main(), 1)
        collect.assert_not_called()

    @patch("main.sys.argv", ["main.py", "--test"])
    @patch.dict("os.environ", {"SLACK_WEBHOOK_URL": "fake"}, clear=True)
    @patch("main.save_state")
    @patch("main.requests.post", return_value=Mock(status_code=200, text="ok"))
    def test_slack_test_without_resend(self, post, save):
        self.assertEqual(m.main(), 0)
        post.assert_called_once()
        save.assert_not_called()

    @patch("main.fetch_bms")
    @patch("main.parse_movie_info", return_value={"name": m.MOVIE, "language": "English"})
    @patch("main.parse_shows")
    def test_scope(self, parse, info, fetch):
        fetch.return_value = {"data": {"showtimeWidgets": []}}
        parse.side_effect = [[entry(venue="INOX")[0], entry()[0]], [entry()[0]],
                             [entry(venue="INOX")[0]], [entry()[0]]]
        groups, failed = m.collect()
        self.assertFalse(failed)
        self.assertEqual(set(groups), {"rox", "iv:ROX", "iv:INOX"})
        self.assertEqual(len(groups["iv:INOX"]), 1)
        info.return_value = {"name": m.MOVIE, "language": "Tamil"}
        self.assertEqual(m.collect(), ({}, True))
