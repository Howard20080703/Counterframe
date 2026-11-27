import json
import threading
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from counter import Board, Handler
from board_fonts import BoardFonts
from instagram_counter import Account, Reading, read_graph


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.account = Account.parse({"provider": "instagram", "token": "example-token"})
        self.connection = self.enter_patch("instagram_counter.http.client.HTTPSConnection")
        self.client = self.connection.return_value

    def enter_patch(self, target):
        manager = patch(target)
        self.addCleanup(manager.stop)
        return manager.start()

    def graph(self, body, status=200, headers=None, account=None):
        response = self.client.getresponse.return_value
        response.status, response.headers = status, headers or {}
        response.read.return_value = json.dumps(body).encode()
        return read_graph(account or self.account)

    def test_both_graph_endpoints_use_bearer_only(self):
        fb = Account.parse({"provider": "facebook", "token": "example-token", "accountId": "123"})
        profile = {"username": "example.test", "followers_count": 0}
        for account, host, path, data in ((self.account, "instagram", "me", {"data": [profile]}),
                                           (fb, "facebook", "123", profile)):
            self.assertEqual(self.graph(data, account=account), Reading(delay=20, count="0", username="example.test"))
            self.connection.assert_called_with("graph." + host + ".com", timeout=8)
            self.client.request.assert_called_with("GET", "/v27.0/" + path + "?fields=username,followers_count",
                headers={"Authorization": "Bearer example-token", "Accept": "application/json"})
        self.assertNotIn("example-token", repr(fb))
        for invalid in ({"accountId": "../secret"}, {"accountId": "３"}, {"accountId": 3},
                        {"provider": "facebook"}, {"provider": "other"}, {"token": "x\r\nInjected: 1"},
                        {"token": "x" * 2049}, {"host": "unknown.example"}):
            with self.assertRaises(ValueError):
                Account.parse({"provider": "instagram", "token": "example", **invalid})

    def test_graph_failure_validation_redirect_and_retry_advice(self):
        self.assertEqual(self.graph({}, 302, {"Location": "https://example.org"}).code, "upstream")
        self.assertEqual(self.client.request.call_count, 1)
        self.client.getresponse.return_value.read.assert_not_called()
        self.assertEqual(self.graph({"error": {"code": 190, "message": "do not echo"}}, 400), Reading("invalid_token", 0))
        self.assertEqual(self.graph({}, 403), Reading("permission", 0))
        self.assertEqual(self.graph({}, 429, {"Retry-After": "320"}), Reading("rate_limited", 320))
        usage = {"X-Business-Use-Case-Usage": '{"account":[{"type":"instagram","estimated_time_to_regain_access":8}]}'}
        self.assertEqual(self.graph({"error": {"code": 613}}, 400, usage), Reading("rate_limited", 480))
        profile = {"username": "example", "followers_count": 21}
        self.assertEqual(self.graph(profile, headers={"X-App-Usage": '{"call_count":91}'}).delay, 300)
        for value in (-1, True, "12", 2**53, "1.2K"):
            self.assertEqual(self.graph(dict(profile, followers_count=value)).code, "invalid_response")
        self.assertEqual(self.graph({"data": [profile, profile]}).code, "invalid_response")
        self.assertEqual(self.graph(dict(profile, username="x" * 65537)).code, "invalid_response")
        self.assertEqual(self.graph({"username": "bad\nname", "followers_count": 1}).code, "invalid_response")


class InstagramSessionTests(unittest.TestCase):
    def test_coalesces_views_updates_units_and_drops_expired_counts(self):
        board = Board()
        ig = board.instagram
        account = Account.parse({"provider": "instagram", "token": "example"})
        fixed_clock = Mock()
        fixed_clock.time.return_value, fixed_clock.monotonic.return_value = 1000, 100
        samples = [Reading(delay=20, count="999", username="example"), Reading(delay=20, count="1000", username="example"),
                   Reading("rate_limited", delay=200)]
        with patch("instagram_counter.time", fixed_clock), patch("instagram_counter.read_graph", side_effect=samples) as read:
            with board.lock:
                ig.connect(account)
                first = ig.worker
                for _ in range(15):
                    self.assertEqual(ig.snapshot()["status"], "connecting")
                    self.assertIs(ig.worker, first)
            first.join(2)
            self.assertEqual((ig.snapshot()["status"], ig.snapshot()["count"], ig.snapshot()["updatedAt"]), ("live", "999", 1000))
            for n in (120, 159):
                fixed_clock.monotonic.return_value = n
                fixed_clock.time.return_value = 900 + n
                with board.lock:
                    state = ig.snapshot()
                    thread = ig.worker
                self.assertEqual(state["status"], "live" if n == 120 else "stale")
                thread.join(2)
                self.assertEqual(ig.snapshot()["count"], "1000")
            self.assertEqual((ig.snapshot()["status"], ig.snapshot()["code"], ig.snapshot()["retryAfter"]), ("stale", "rate_limited", 200))
            with board.lock:
                ig.connect(None)
                self.assertIsNone(ig.snapshot()["count"])
                ig.connect(account)
                self.assertIsNone(ig.worker)
                self.assertEqual(ig.snapshot()["retryAfter"], 200)
            self.assertEqual(read.call_count, 3)

    def test_old_request_cannot_overwrite_new_account_or_hide_youtube(self):
        board = Board()
        board.count, board.manual_updated = "123", 1
        started, release = threading.Event(), threading.Event()

        def fetch(account):
            started.set()
            release.wait(3)
            return Reading(delay=20, count="24", username="old")

        with patch("instagram_counter.read_graph", side_effect=fetch) as read:
            with board.lock:
                board.instagram.connect(Account.parse({"provider": "instagram", "token": "first"}))
                thread = board.instagram.worker
            self.assertTrue(started.wait(1))
            with board.lock:
                board.instagram.connect(Account.parse({"provider": "instagram", "token": "different"}))
            release.set()
            thread.join(2)
            state = board.instagram.snapshot()
            self.assertEqual((state["status"], state["count"], state["username"]), ("connecting", None, None))
            self.assertEqual(board.snapshot()["count"], "123")
            self.assertEqual(read.call_count, 1)


class InstagramRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "style.json"
        self.path.write_text('{"height":96, "titleText":"YT"}')
        self.server = SimpleNamespace(board=Board(self.path), server_port=5091,
                                     session_key="c" * 43, fonts=BoardFonts([]))

    def call(self, path, body=None, revision=None, private=False, origin="same-origin"):
        handler = Handler.__new__(Handler)
        handler.server, handler.path, handler.headers = self.server, path, Message()
        handler.headers["Host"] = "127.0.0.1:5091"
        if private:
            handler.headers["Cookie"] = "cf_desktop=" + self.server.session_key
        result = []
        handler.send = lambda status, data, *args: result.append((status, data))
        if body is None:
            handler.do_GET()
        else:
            raw = json.dumps(body).encode()
            handler.rfile = BytesIO(raw)
            handler.headers["Content-Length"] = str(len(raw))
            handler.headers["Sec-Fetch-Site"] = origin
            if revision:
                handler.headers["If-Match"] = revision
            handler.do_POST()
        return result.pop()

    def test_private_state_persistent_styles_and_public_sources_are_separate(self):
        self.assertEqual(self.call("/board/instagram")[0], 200)
        self.assertEqual(self.call("/api/state/instagram")[0], 404)
        state = self.call("/api/state/instagram", private=True)[1]
        self.assertEqual((state["instagram"]["status"], state["style"]["titleText"], state["style"]["height"]),
                         ("disconnected", "追蹤人數", 96))
        revision = state["styleRevision"]
        data = {"titleText": "My IG", "height": 48}
        self.assertEqual(self.call("/api/instagram/style", data, revision, True)[0], 200)
        self.assertEqual(self.call("/api/instagram/style", data, revision, True)[0], 412)
        self.assertEqual(self.call("/api/instagram/style", data, private=True)[0], 428)
        self.assertEqual(self.call("/api/output/instagram")[1]["style"]["titleText"], "My IG")
        self.assertEqual(self.call("/api/output")[1]["style"]["titleText"], "YT")
        self.assertEqual(Board(self.path).instagram_style["height"], 48)
        self.assertEqual(self.call("/api/output/instagram")[1].keys(), self.call("/api/output")[1].keys())
        self.assertNotIn("instagram", self.call("/api/state", private=True)[1])

    def test_both_output_routes_publish_their_own_effects(self):
        effects = {"opacity":0, "paperOpacity":24, "shadowStrength":100}
        ig_effects = {"opacity":76, "paperOpacity":100, "shadowStrength":0}
        for route, suffix, changes in (("/api/style", "", effects),
                                       ("/api/instagram/style", "/instagram", ig_effects)):
            state = self.call("/api/state" + suffix, private=True)[1]
            self.assertEqual(self.call(route, changes, state["styleRevision"], private=True)[0], 200)
        self.server.board = Board(self.path)
        for suffix, changes in (("", effects), ("/instagram", ig_effects)):
            public = self.call("/api/output" + suffix)[1]["style"]
            self.assertEqual(public, self.call("/api/state" + suffix, private=True)[1]["style"])
            self.assertEqual({k: public[k] for k in changes}, changes)

    def test_connection_authority_credentials_and_live_output(self):
        board = self.server.board
        data = {"provider": "instagram", "token": "example-local-only"}
        revision = board.instagram.revision
        connect = "/api/instagram/connect"
        self.assertEqual(self.call(connect, data, revision)[0], 403)
        self.assertEqual(self.call(connect, data, revision, True, origin="cross-site")[0], 403)
        self.assertEqual(self.call(connect, data, private=True)[0], 428)
        self.assertEqual(self.call(connect, {**data, "accountId": "user"}, revision, True)[0], 400)
        pause = threading.Event()

        def read(account):
            pause.wait(2)
            return Reading(delay=20, count="12345", username="example_private")

        with patch("instagram_counter.read_graph", side_effect=read):
            status, saved = self.call(connect, data, revision, True)
            self.assertEqual(status, 200)
            self.assertEqual(self.call(connect, data, revision, True)[0], 412)
            thread = board.instagram.worker
            pause.set()
            thread.join(2)
            published = self.call("/api/output/instagram")[1]
            self.assertEqual((published["active"], published["count"]), (True, "12345"))
            self.assertNotIn("example_private", repr(published))
            self.assertNotIn("example-local-only", repr(self.call("/api/state/instagram", private=True)[1]))
            self.assertFalse(self.call("/api/output")[1]["active"])
            board.instagram.deadline = 0
            expired = self.call("/api/output/instagram")[1]
            self.assertEqual((expired["active"], expired["count"]), (False, None))
            stale = self.call("/api/state/instagram", private=True)[1]["instagram"]
            self.assertEqual((stale["status"], stale["count"]), ("stale", "12345"))
            self.assertEqual(self.call("/api/instagram/disconnect", {}, saved["revision"], True)[0], 200)
            self.assertFalse(self.call("/api/output/instagram")[1]["active"])
            self.assertIsNone(board.instagram.account)
            self.assertEqual(list(Path(self.temp.name).iterdir()), [self.path])
