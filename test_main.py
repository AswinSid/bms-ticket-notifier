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

    @patch("main.time.sleep")
    @patch("main.deliver", side_effect=[True, False, True, True])
    def test_retry(self, send, sleep):
        state = {}
        groups = {"rox": [entry()]}
        m.update(state, groups)
        self.assertTrue(m.flush(state))
        m.update(state, groups)
        self.assertFalse(m.flush(state))
        self.assertEqual([c.args[0][:5] for c in send.call_args_list], ["[1/3]", "[2/3]", "[2/3]", "[3/3]"])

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
    @patch("main.time.sleep")
    def test_slack_test(self, sleep, post, save):
        self.assertEqual(m.main(), 0)
        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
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

    @patch("main.fetch_bms", return_value=None)
    def test_rotation(self, fetch):
        rotation = {}
        for i in range(5):
            m.collect(rotation)
            self.assertEqual(fetch.call_count, i + 1)
        self.assertEqual([c.args[0] for c in fetch.call_args_list], list(m.EVENTS) + ["ET00526289"])

    @patch("main.requests.get", return_value=Mock(status_code=429, headers={"Retry-After": "3600"}))
    def test_pause(self, get):
        with self.assertRaises(m.AccessPaused) as error:
            m.collect({})
        self.assertEqual(error.exception.args, (3600,))
        get.assert_called_once()

    def test_screen_labels(self):
        for n in range(1, 5):
            self.assertEqual(m.auditorium({"additionalData": {"screenNo": n}}), f"Screen {n}")
        self.assertEqual(m.auditorium({"screenAttr": "Screen Ripple"}), "Ripple")
        self.assertEqual(m.auditorium({"screenAttr": "4K DOLBY ATMOS"}), "")
        self.assertEqual(m.auditorium({"screenAttr": "DOLBY 7.1"}), "")

    @patch("main.fetch_bms")
    @patch("main.parse_movie_info", return_value={"name": m.MOVIE, "language": "English"})
    def test_four_rooms_same_time(self, info, fetch):
        card = {"type": "venue-card", "additionalData": {"venueCode": "RDTS", "venueName": "ROX"},
                "showtimes": [{"title": "04:00 AM", "additionalData": {
                    "showDateCode": m.DATE, "showTimeCode": "0400", "screenName": f"Screen {n}"}}
                    for n in range(1, 5)]}
        fetch.return_value = {"data": {"showtimeWidgets": [{"type": "groupList", "data": [
            {"type": "venueGroup", "data": [card]}]}]}}
        groups, failed = m.collect({"ET00526287": "Infinity Vision 2D"})
        self.assertFalse(failed)
        state = {}
        m.update(state, groups)
        self.assertEqual(len(state["pending"]), 4)
        self.assertIn("Screen 4", list(state["pending"].values())[-1]["text"])
        state["pending"].clear()
        m.update(state, groups)
        self.assertEqual(state["pending"], {})
