import json
import threading
import time
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch, Mock

from counter import Board, Handler, exact_count, GOOGLE_ACCOUNT_CHOOSER


CHANNEL = "UC" + "a" * 22


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.board = Board(self.folder / "style.json")
        self.addCleanup(self.stop_reader)

    def stop_reader(self):
        with self.board.lock:
            self.board.reset()
        if self.board.worker:
            self.board.worker.join(2)

    def wait(self, test):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if test():
                return
            time.sleep(0.01)
        self.fail("source worker did not reach expected state")

    def post(self, path, data, revision=None, authenticated=True):
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace(board=self.board, server_port=5091, session_key="a"*43)
        handler.path = "/api/" + path
        raw = json.dumps(data).encode()
        handler.rfile = BytesIO(raw)
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:5091"
        handler.headers["Origin"] = "http://127.0.0.1:5091"
        handler.headers["Content-Length"] = str(len(raw))
        if authenticated:
            handler.headers["Cookie"] = "cf_desktop=" + "a"*43
        if revision is not None:
            handler.headers["If-Match"] = revision
        result = []
        handler.send = lambda status, body: result.append(status)
        handler.do_POST()
        return result[0]

    def test_manual_precision(self):
        for value in ("10,362", "1\n0\n,\n3\n6\n2", "１０，３６２", "10362"):
            self.assertEqual(exact_count(value), "10362")
        self.assertEqual(exact_count("0"), "0")
        for value in (123, "00", "10.3K", "1.03 萬", "10,36", "1\n22", "9" * 16, None):
            self.assertIsNone(exact_count(value))
        start = self.board.source_revision
        self.assertEqual(self.post("manual", {"count": "10,362"}, start), 200)
        self.assertEqual(self.board.snapshot()["count"], "10362")
        self.assertGreater(self.board.manual_updated, 0)
        self.assertEqual(self.post("manual", {"count": "123"}, start), 412)
        self.assertEqual(self.post("manual/stop", {}, start), 412)
        self.assertEqual(self.post("manual/stop", {}, self.board.source_revision), 200)
        self.assertFalse(self.board.snapshot()["active"])

    def test_direct_full_digits_and_loss_of_source(self):
        self.board.direct = {"channel": CHANNEL, "status": "waiting"}
        self.board.observe({"status": "live", "count": "10363"})
        self.assertEqual(self.board.snapshot()["count"], "10363")
        self.board.observe({"status": "unstable"})
        self.board.last_read -= 3
        self.assertFalse(self.board.snapshot()["active"])
        self.board.observe({"status": "live", "count": "10364"})
        self.assertEqual(self.board.snapshot()["count"], "10364")
        self.board.last_read -= 9
        self.assertFalse(self.board.snapshot()["active"])
        self.board.observe({"status": "live", "count": "10.3K"})
        self.assertEqual(self.board.direct["status"], "error")
        self.board.observe({"status": "signin"})
        self.assertIsNone(self.board.snapshot()["count"])

    def test_start_and_reconnect_share_one_invisible_reader(self):
        def read(channel, profile, emit, stop):
            self.assertEqual(channel, CHANNEL)
            self.assertEqual(profile, self.folder / "browser-profile")
            emit({"status": "live", "count": "10363"})
            stop.wait(4)
            emit({"status": "live", "count": "999"})  # late result after a source change

        with patch("counter.hidden_studio.run", side_effect=read) as reader, patch("counter.subprocess.Popen") as opened:
            initial = self.board.source_revision
            self.assertEqual(self.post("direct/start", {"channel": CHANNEL}, initial), 200)
            self.wait(lambda: self.board.snapshot()["count"] == "10363")
            version = self.board.source_revision
            self.assertEqual(self.post("direct/start", {"channel": CHANNEL}, version), 200)
            self.assertEqual(self.board.source_revision, version)
            self.assertEqual(self.post("direct/signin", {}, version), 409)
            self.assertEqual(self.post("manual", {"count": "13"}, initial), 412)
            self.assertEqual(self.post("manual", {"count": "13"}, version), 200)
            self.board.worker.join(2)
            self.assertEqual(self.board.snapshot()["count"], "13")
            reader.assert_called_once()
            opened.assert_not_called()

    def test_explicit_login_yields_profile_then_resumes_without_another_window(self):
        retired = threading.Event()
        signed_in = threading.Event()
        def read(channel, profile, emit, stop):
            emit({"status": "live", "count": "10364"} if signed_in.is_set() else {"status": "signin"})
            stop.wait(5)
            retired.set()

        browser = Mock(pid=123)
        browser.poll.side_effect = lambda: 0 if signed_in.is_set() else None
        def launch(args, **options):
            self.assertTrue(retired.is_set())
            self.assertIn(GOOGLE_ACCOUNT_CHOOSER, args)
            self.assertIn("--new-window", args)
            self.assertIn(f"--user-data-dir={self.folder / 'browser-profile'}", args)
            self.assertFalse(any("debugging" in arg or "studio.youtube.com" in arg for arg in args))
            return browser

        with patch("counter.sys.platform", "win32"), patch("counter.hidden_studio.run", side_effect=read) as hidden, \
                patch("counter.hidden_studio.browser_executable", return_value="/browser"), \
                patch("counter.subprocess.Popen", side_effect=launch) as opened:
            self.board.save_shortcut({"channel": CHANNEL, "label": "@頻道"})
            self.board.attach_saved_channel()
            self.wait(lambda: self.board.snapshot()["direct"]["canSignIn"])
            opened.assert_not_called()
            previous = self.board.source_revision
            self.assertEqual(self.post("direct/signin", {}, previous, False), 403)
            self.assertEqual(self.post("direct/signin", {}, previous), 200)
            self.wait(lambda: (self.folder/"signin-pid.json").exists())
            self.assertEqual(self.post("direct/signin", {}, previous), 412)
            self.assertEqual(self.post("background/resume", {}), 200)
            self.assertEqual(self.post("direct/signin", {}, self.board.source_revision), 409)
            self.assertIsNone(self.board.snapshot()["count"])
            def finish(pid):
                self.assertEqual(pid, browser.pid)
                signed_in.set()
                return True
            with patch.object(self.board, "close_google_login", side_effect=finish) as close:
                self.wait(lambda: self.board.direct["status"] == "signing_in")
                self.assertEqual(self.post("direct/finish-signin", {}, self.board.source_revision, False), 403)
                self.assertEqual(self.post("direct/finish-signin", {}, previous), 412)
                self.assertEqual(self.post("direct/finish-signin", {}, self.board.source_revision), 200)
                self.assertEqual(self.post("direct/finish-signin", {}, self.board.source_revision), 200)
                self.wait(lambda: self.board.snapshot()["count"] == "10364")
                close.assert_called_once_with(browser.pid)
            self.assertFalse((self.folder/"signin-pid.json").exists())
            self.assertEqual(hidden.call_count, 2)
            opened.assert_called_once()

    def test_mac_explicit_login_uses_activating_launcher_and_actual_browser_pid(self):
        with patch("counter.sys.platform", "darwin"), patch("counter.build_reader", return_value="/reader"), \
                patch("counter.subprocess.check_output", return_value=b"654\n") as opened:
            self.assertEqual(self.board.open_google_login("/browser"), 654)
            args = opened.call_args.args[0]
            self.assertEqual(args, ["/reader", "--open-google-login", "/browser", str(self.board.profile), GOOGLE_ACCOUNT_CHOOSER])
            self.assertTrue(args[-1].startswith("https://accounts.google.com/AccountChooser?"))
            self.assertNotIn("studio.youtube.com", args[-1])

    def test_unsupported_studio_does_not_publish_or_prompt_for_login(self):
        self.board.direct = {"channel": CHANNEL, "status": "searching"}
        self.board.observe({"status": "live", "count": "54321"})
        with patch.object(self.board, "open_google_login") as opened:
            self.board.observe({"status": "unsupported"})
            state = self.board.snapshot()
            self.assertEqual(state["direct"]["status"], "unsupported")
            self.assertFalse(state["active"])
            self.assertIsNone(state["count"])
            opened.assert_not_called()

    def test_restart_waits_for_user_login_and_reuses_saved_channel(self):
        in_login = threading.Event()
        in_login.set()
        (self.folder / "signin-pid.json").write_text("123")
        self.board.save_shortcut({"channel": CHANNEL, "label": "@頻道"})
        self.board = Board(self.folder / "style.json")
        def read(channel, profile, emit, stop):
            emit({"status": "live", "count": "10362"})
            stop.wait(3)
        with patch("counter.process_running", side_effect=lambda p: in_login.is_set()), \
                patch("counter.hidden_studio.run", side_effect=read) as hidden, patch("counter.subprocess.Popen") as opened:
            self.board.attach_saved_channel()
            self.wait(lambda: self.board.direct["status"] == "signing_in")
            self.assertEqual(self.board.direct["channel"], CHANNEL)
            hidden.assert_not_called()
            with patch.object(self.board, "close_google_login", return_value=False) as close:
                self.assertEqual(self.post("direct/finish-signin", {}, self.board.source_revision), 200)
                self.wait(lambda: self.board.direct["status"] == "close_login_manually")
                self.assertEqual(self.post("direct/finish-signin", {}, self.board.source_revision), 200)
                close.assert_called_once_with(123)
                hidden.assert_not_called()
            in_login.clear()
            self.wait(lambda: self.board.snapshot()["count"] == "10362")
            opened.assert_not_called()

    def test_failed_or_stalled_reader_can_retry_in_background(self):
        def read(channel, profile, emit, stop):
            emit({"status": "live", "count": "100"})
            stop.wait(3)

        with patch("counter.hidden_studio.run", side_effect=read) as hidden, patch("counter.subprocess.Popen") as opened:
            self.board.connect(CHANNEL)
            self.wait(lambda: self.board.snapshot()["count"] == "100")
            self.board.last_event -= 10
            self.assertEqual(self.board.snapshot()["direct"]["status"], "error")
            self.board.connect(CHANNEL)
            self.wait(lambda: self.board.snapshot()["count"] == "100")
            self.assertEqual(hidden.call_count, 2)
            opened.assert_not_called()

    def test_resume_preserves_other_active_sources(self):
        self.assertEqual(self.post("background/resume", {}, authenticated=False), 403)
        self.assertEqual(self.post("background/resume", {}), 409)
        self.board.shortcut = {"channel": CHANNEL, "label": ""}
        self.assertEqual(self.post("manual", {"count": "13"}, self.board.source_revision), 200)
        with patch("counter.hidden_studio.run") as hidden:
            self.assertEqual(self.post("background/resume", {}), 200)
            self.assertEqual(self.board.snapshot()["count"], "13")
            hidden.assert_not_called()

    def test_old_clients_cannot_replace_output(self):
        for path in ("frame", "session", "studio/start", "studio/reading", "direct/open", "direct/access"):
            self.assertEqual(self.post(path, {}), 404)
        self.assertEqual(self.post("manual", {"count": "1"}), 428)
