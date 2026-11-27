import unittest
from email.message import Message
from http.cookies import SimpleCookie
from types import SimpleNamespace
from urllib.parse import urlencode

from counter import Board, Handler
from board_fonts import BoardFonts
from unittest.mock import patch


class DesktopSurfaceTests(unittest.TestCase):
    def setUp(self):
        faces = [{"full": "Example " + w, "postscript": "Example-" + w, "aliases": [],
                  "weight": value, "digits": True, "chinese": False, "italic": False,
                  "_path": "/private/sample.ttc", "_index": i}
                 for i, (value, w) in enumerate([(400, "Regular"), (700, "Bold")])]
        fonts = BoardFonts([{"family": "Example", "label": "範例", "aliases": [], "faces": faces}])
        self.server = SimpleNamespace(server_port=5091, board=Board(), fonts=fonts,
                                      launch_key="a" * 43, session_key="b" * 43)

    def get(self, path, cookie=""):
        handler = Handler.__new__(Handler)
        handler.server, handler.path = self.server, path
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:5091"
        handler.headers["Cookie"] = cookie
        result = {"headers": {}}
        handler.send = lambda status, body, *args: result.update(status=status, body=body)
        handler.send_response = lambda status: result.update(status=status)
        handler.send_header = lambda key, value: result["headers"].update({key: value})
        handler.end_headers = lambda: None
        handler.do_GET()
        return result

    def test_output_read_only_and_settings_private(self):
        for url in ("/", "/desktop", "/api/state", "/api/fonts", "/settings.js", "/launch/incorrect"):
            self.assertEqual(self.get(url)["status"], 404)
        self.assertEqual(self.get("/board")["status"], 200)
        self.assertEqual(set(self.get("/api/output")["body"]), {"active", "count", "style", "fontFace", "titleFontFace"})
        self.assertEqual(self.get("/api/health")["body"]["protocol"], 4)

    def test_native_launch_opens_desk(self):
        response = self.get("/launch/" + self.server.launch_key)
        self.assertEqual((response["status"], response["headers"]["Location"]), (303, "/desktop"))
        cookie = SimpleCookie(response["headers"]["Set-Cookie"])["cf_desktop"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        for url in ("/desktop", "/api/state", "/api/fonts", "/settings.js"):
            self.assertEqual(self.get(url, "cf_desktop=" + cookie.value)["status"], 200)
        self.assertEqual(self.get("/api/state", "cf_desktop=" + self.server.launch_key)["status"], 404)

    def test_font_asset_exposes_only_the_applied_face_without_private_paths(self):
        cookie = "cf_desktop=" + self.server.session_key
        family, = self.get("/api/fonts", cookie)["body"]["fonts"]
        self.assertNotIn("_path", str(family))
        self.assertNotIn("_index", str(family))
        regular, bold = [face["url"] for face in family["faces"]]
        self.assertEqual(self.get(regular)["status"], 404)
        self.server.board.style.update(font="範例", weight=600)
        chosen = self.get("/api/output")["body"]["fontFace"]
        self.assertEqual((chosen["url"], chosen["full"]), (bold, "Example Bold"))
        with patch("board_fonts.board_glyphs", return_value=b"subset") as read:
            self.assertEqual(self.get(regular)["status"], 404)
            read.assert_not_called()
            self.assertEqual(self.get(bold)["body"], b"subset")
            self.assertEqual(self.get(regular, cookie)["body"], b"subset")
            self.assertEqual(self.get("/board-font/../../unknown", cookie)["status"], 404)
        self.server.board.style["font"] = "Example-Regular"
        self.assertEqual(self.get("/api/output")["body"]["fontFace"]["url"], regular)

    def test_title_subset_follows_applied_text_and_face(self):
        style = self.server.board.style
        style.update(font="Example", titleFont="Example-Regular", titleText="A人 & 1")
        cookie = "cf_desktop=" + self.server.session_key
        regular, bold = [f["url"] for f in self.server.fonts.catalog[0]["faces"]]
        query = "?" + urlencode({"title": style["titleText"]})
        with patch("board_fonts.board_glyphs", return_value=b"subset") as build:
            self.assertIsNone(self.get("/api/output")["body"]["titleFontFace"])
            self.assertEqual(self.get(regular + query)["status"], 404)  # auto hides the title on float
            style["template"] = "plate"
            output = self.get("/api/output")["body"]
            self.assertEqual(output["titleFontFace"]["url"], regular)
            self.assertEqual(output["fontFace"]["url"], bold)
            self.assertEqual(self.get("/api/state", cookie)["body"]["titleFontFace"], output["titleFontFace"])
            self.assertEqual(self.get(regular)["status"], 404)
            self.assertEqual(self.get(bold + query)["status"], 404)
            self.assertEqual(self.get(regular + "?title=private")["status"], 404)
            build.assert_not_called()
            self.assertEqual(self.get(regular + query)["status"], 200)
            self.assertEqual(set(build.call_args.kwargs["glyphs"]), set(style["titleText"]))
            self.assertEqual(self.get(bold + "?title=private", cookie)["status"], 200)
            for query_text in ("?title=A&title=B", "?title=%0A", "?title=+", "?bad=A", "?title=" + "A" * 81):
                self.assertEqual(self.get(regular + query_text, cookie)["status"], 404)
            style.update(titleMode="show", template="classic", titleFont="")
            self.assertEqual(self.get(bold + query)["status"], 200)  # inherits digit font
            style.update(titleMode="hide")
            self.assertIsNone(self.get("/api/output")["body"]["titleFontFace"])
            self.assertEqual(self.get(bold + query)["status"], 404)

    def test_pinned_variant_scope_and_real_weights_for_digit_and_title(self):
        def entry(name):
            return {"family": name, "label": name, "aliases": [name + "-Italic"], "faces": [
                {"full": name + " " + variant, "postscript": name + "-" + variant, "aliases": [],
                 "weight": weight, "italic": variant == "Italic", "digits": True, "chinese": False, **extra}
                for variant, weight, extra in [("Thin", 250, {}), ("Regular", 380, {}), ("Italic", 380, {}),
                    ("Flex", 400, {"weightMin": 300, "weightDefault": 400, "weightMax": 820})]]}
        self.server.fonts = BoardFonts([entry("A"), entry("B")])
        style = self.server.board.style
        style.update(font="A", fontVariant="A Italic", weight=625, titleMode="show")
        def choices():
            data = self.get("/api/output")["body"]
            return [(data[key]["postscript"], data[key]["effectiveWeight"]) for key in ("fontFace", "titleFontFace")]
        self.assertEqual(choices(), [("A-Italic", 380), ("A-Italic", 380)])
        style["titleFont"] = "B"
        self.assertEqual(choices(), [("A-Italic", 380), ("B-Flex", 625)])
        style["fontVariant"] = "B-Italic"  # invalid family membership; ignore an obsolete or forged pin
        self.assertEqual(choices(), [("A-Flex", 625), ("B-Flex", 625)])
        style.update(font="A-Italic", weight=999)
        self.assertEqual(choices(), [("A-Italic", 380), ("B-Flex", 820)])
        style.update(font="A", fontVariant="", weight=250)
        self.assertEqual(choices(), [("A-Thin", 250), ("B-Thin", 250)])
