import unittest
from unittest.mock import patch, Mock
import main as m

SECRETS = {key: "fake" for names in m.CHANNEL_SECRETS.values() for key in names}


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

    @patch("main.deliver", side_effect=[True, False, True])
    def test_retry(self, send):
        state = {}
        groups = {"rox": [entry()]}
        m.update(state, groups)
        self.assertTrue(m.flush(state))
        m.update(state, groups)
        self.assertFalse(m.flush(state))
        self.assertEqual([c.args[0] for c in send.call_args_list], ["Slack", "Resend", "Resend"])

    @patch.dict("os.environ", SECRETS, clear=True)
    @patch("main.requests.post")
    def test_transport(self, post):
        post.return_value = Mock(status_code=200, text="ok")
        post.return_value.json.return_value = {"id": "mail"}
        self.assertTrue(m.deliver("Slack", "test"))
        self.assertTrue(m.deliver("Resend", "test"))
        post.return_value.status_code = 400
        self.assertFalse(m.deliver("Slack", "test"))

    @patch("main.sys.argv", ["main.py"])
    @patch("main.collect", return_value=({"rox": [entry()]}, False))
    @patch("main.save_state")
    @patch("main.load_state", return_value={})
    @patch("main.requests.post")
    def test_missing_channel_retries_only_that_channel(self, post, load, save, collect):
        post.return_value = Mock(status_code=200, text="ok")
        post.return_value.json.return_value = {"id": "mail"}
        for missing, channel in [("SLACK_WEBHOOK_URL", "Slack"), ("RESEND_API_KEY", "Resend")]:
            load.return_value = {}
            post.reset_mock()
            with patch.dict("os.environ", {**SECRETS, missing: ""}, clear=True):
                self.assertEqual(m.main(), 1)
                post.assert_called_once()
                state = save.call_args.args[0]
                self.assertEqual(next(iter(state["pending"].values()))["send"], [channel])
            load.return_value = state
            with patch.dict("os.environ", SECRETS, clear=True):
                self.assertEqual(m.main(), 0)
                self.assertEqual(post.call_count, 2)
                self.assertEqual(state["pending"], {})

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
