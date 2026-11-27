import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, TTCollection
from board_fonts import board_glyphs


def make_face(name, fs_type=0):
    builder = FontBuilder(1000, isTTF=True)
    glyphs = [".notdef", "one", "person", "A"]
    builder.setupGlyphOrder(glyphs)
    builder.setupCharacterMap({49: "one", ord("人"): "person", 65: "A"})
    builder.setupGlyf({glyph: TTGlyphPen(None).glyph() for glyph in glyphs})
    builder.setupHorizontalMetrics({glyph: (512, 0) for glyph in glyphs})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Example", "styleName": name,
                            "psName": "Demo-" + name, "fullName": "Demo " + name})
    builder.setupOS2(fsType=fs_type)
    builder.setupPost()
    return builder.font


class BoardGlyphTests(unittest.TestCase):
    def test_correct_collection_face_and_subset(self):
        with tempfile.TemporaryDirectory() as folder:
            collection = TTCollection()
            collection.fonts = [make_face("Regular"), make_face("Heavy")]
            path = Path(folder) / "type.ttc"
            collection.save(path)
            # Some installed fonts use a different PostScript spelling in Core Text.
            data = board_glyphs(str(path), None, "CoreText-Heavy", "Demo Heavy")
            self.assertEqual(data[:4], b"wOFF")
            with TTFont(BytesIO(data)) as font:
                self.assertEqual(font["name"].getDebugName(6), "Demo-Heavy")
                self.assertEqual(set(font.getBestCmap()), {49, ord("人")})
            self.assertIsNone(board_glyphs(str(path), 0, "Demo-Heavy", "Demo Heavy"))
            self.assertIsNone(board_glyphs(str(path), None, "Unknown", "Unknown"))
            label = board_glyphs(str(path), None, "Demo-Heavy", glyphs="A人")
            with TTFont(BytesIO(label)) as font:
                self.assertEqual(set(font.getBestCmap()), {ord("A"), ord("人")})

    def test_honor_embedding_and_subset_restrictions(self):
        with tempfile.TemporaryDirectory() as folder:
            for flags in (2, 0x100, 0x200):
                path = Path(folder) / f"{flags}.ttf"
                make_face("Regular", flags).save(path)
                self.assertIsNone(board_glyphs(str(path), 0, "Demo-Regular", "Demo Regular"))
                self.assertIsNone(board_glyphs(str(path), 0, "Demo-Regular", glyphs="A"))
