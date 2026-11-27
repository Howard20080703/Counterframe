import json
import threading
import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from counter import Board, Handler


class SharedPreferenceTests(unittest.TestCase):
    def request(self, board, key, value, revision):
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace(board=board, server_port=5091, session_key="a"*43)
        handler.path = "/api/" + key
        raw = json.dumps(value).encode()
        handler.rfile = BytesIO(raw)
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:5091"
        handler.headers["Origin"] = "http://127.0.0.1:5091"
        handler.headers["Content-Length"] = str(len(raw))
        handler.headers["Cookie"] = "cf_desktop=" + "a"*43
        if revision:
            handler.headers["If-Match"] = revision
        result = []
        handler.send = lambda status, data: result.append((status, data))
        handler.do_POST()
        return result[0]

    def test_fit_mode_migrates_old_styles_and_roundtrips(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            path.write_text('{"height":96}')
            board = Board(path)
            self.assertEqual((board.style["fitMode"], board.style["height"]), ("shrink", 96))
            self.assertEqual(self.request(board, "style", {"fitMode":"invalid"}, board.style_revision)[0], 400)
            self.assertEqual(self.request(board, "style", {"fitMode":"contain"}, board.style_revision)[0], 200)
            self.assertEqual(Board(path).style["fitMode"], "contain")

    def test_legacy_boards_keep_their_own_opacity_and_preset_shadow(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            ig_path = path.with_name("instagram-style.json")
            for template, shadow in (("float", 100), ("plate", 0), ("classic", 0)):
                old = json.dumps({"template": template, "height": 88})
                path.write_text(old)
                board = Board(path)
                self.assertEqual((board.style["opacity"], board.style["paperOpacity"],
                                  board.style["shadowStrength"], board.style["height"]), (100, 100, shadow, 88))
                self.assertEqual(path.read_text(), old)
            board.save_style({"template":"float", "opacity":25, "paperOpacity":31, "shadowStrength":42})
            self.assertEqual(Board(path).instagram_style["shadowStrength"], 42)
            ig_path.write_text('{"template":"float","titleText":"Followers"}')
            ig = Board(path).instagram_style
            self.assertEqual((ig["opacity"], ig["paperOpacity"], ig["shadowStrength"], ig["titleText"]),
                             (100, 100, 100, "Followers"))
            ig_path.write_text('{"template":"plate"}')
            self.assertEqual(Board(path).instagram_style["shadowStrength"], 0)

    def test_opacity_settings_validate_and_survive_partial_saves_and_restart(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            board = Board(path)
            for route, attr in (("style", "style"), ("instagram/style", "instagram_style")):
                def update(data):
                    return self.request(board, route, data, getattr(board, attr + "_revision"))[0]

                for key in ("opacity", "paperOpacity", "shadowStrength"):
                    for invalid in (-1, 101, 0.5, True, "50", None):
                        self.assertEqual(update({key: invalid}), 400)
                for value in (0, 37, 100):
                    effects = dict.fromkeys(("opacity", "paperOpacity", "shadowStrength"), value)
                    self.assertEqual(update(effects), 200)
                    self.assertEqual(update({"height": 96}), 200)
                    reopened = getattr(Board(path), attr)
                    self.assertEqual({key: reopened[key] for key in effects}, effects)
                self.assertEqual(update({"template":"classic"}), 200)
                self.assertEqual(getattr(board, attr)["shadowStrength"], 0)
                self.assertEqual(update({"shadowStrength":23}), 200)
                self.assertEqual(update({"template":"classic"}), 200)
                self.assertEqual(getattr(board, attr)["shadowStrength"], 23)
                self.assertEqual(update({"template":"float", "shadowStrength":0}), 200)
                self.assertEqual(getattr(Board(path), attr)["shadowStrength"], 0)

    def test_interface_preferences_are_independent_and_survive_restart(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            board = Board(path)
            initial = board.interface_revision
            updated = {"theme": "dark", "language": "en"}
            self.assertEqual(self.request(board, "interface", {"theme": "light"}, initial)[0], 400)
            self.assertEqual(self.request(board, "interface", updated, initial)[0], 200)
            self.assertEqual(self.request(board, "interface", updated, initial)[0], 412)
            self.assertEqual(Board(path).interface, updated)
            self.assertFalse(path.exists())
            self.assertFalse(path.with_name("shortcut.json").exists())

    def test_weight_roundtrip_preserves_legacy_values_and_supports_actual_faces(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            path.write_text('{"font":"Example","weight":600}')
            board = Board(path)
            self.assertEqual((board.style["fontVariant"], board.style["weight"]), ("", 600))
            for w in (1, 100, 250, 675, 950, 1000):
                self.assertEqual(self.request(board, "style", {"weight":w, "fontVariant":"Example-斜體"},
                                              board.style_revision)[0], 200)
                self.assertEqual((Board(path).style["weight"], Board(path).style["fontVariant"]), (w, "Example-斜體"))
            for bad in ({"weight":True}, {"weight":0}, {"weight":1001}, {"weight":400.5},
                        {"fontVariant":"A" * 161}, {"fontVariant":"A\n"}, {"fontVariant":{}}):
                self.assertEqual(self.request(board, "style", bad, board.style_revision)[0], 400)

    def test_title_settings_roundtrip_old_styles_and_validate_untrusted_text(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "style.json"
            path.write_text('{"template":"plate","height":96}')
            board = Board(path)
            self.assertEqual((board.style["titleMode"], board.style["titleText"], board.style["titleFont"],
                              board.style["titleScale"]), ("auto", "訂閱人數", "", 21))
            title = {"titleMode":"show", "titleText":"阿鯊　& Équipe 👩‍💻", "titleFont":"範例", "titleScale":34}
            self.assertEqual(self.request(board, "style", title, board.style_revision)[0], 200)
            self.assertEqual(Board(path).style, board.style)
            self.assertEqual(board.style["height"], 96)
            for bad in ({"titleText": "a" * 81}, {"titleText": "\n"}, {"titleText": "\u202e"},
                        {"titleText": 12}, {"titleMode": "invalid"}, {"titleFont": ["A"]},
                        {"titleScale": True}, {"titleScale": 101}, {"titleScale": 9}):
                self.assertEqual(self.request(board, "style", bad, board.style_revision)[0], 400)
            self.assertEqual(self.request(board, "style", {"titleText": ""}, board.style_revision)[0], 200)

    def test_only_one_concurrent_style_save_wins(self):
        board = Board()
        original = board.style_revision
        ready = threading.Barrier(2)
        results = []

        def edit(height):
            ready.wait()
            results.append(self.request(board, "style", {"height": height}, original))

        threads = [threading.Thread(target=edit, args=(height,)) for height in (60, 80)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(status for status, _ in results), [200, 412])
        self.assertEqual(board.style_revision, next(data["revision"] for status, data in results if status == 200))
        self.assertEqual(self.request(board, "style", {"height": 70}, None)[0], 428)

    def test_shortcut_is_shared_persisted_and_clear_blocks_legacy_import(self):
        with TemporaryDirectory() as tmp:
            style_path = Path(tmp) / "style.json"
            board = Board(style_path)
            original = board.shortcut_revision
            saved = {"channel": "UC" + "a" * 22, "label": "@範例頻道"}
            status, result = self.request(board, "shortcut", saved, original)
            self.assertEqual(status, 200)
            self.assertEqual(Board(style_path).shortcut, saved)
            cleared = {"channel": "", "label": ""}
            self.assertEqual(self.request(board, "shortcut", cleared, result["revision"])[0], 200)
            reopened = Board(style_path)
            self.assertEqual(reopened.shortcut, cleared)
            self.assertEqual(self.request(reopened, "shortcut", saved, original)[0], 412)
