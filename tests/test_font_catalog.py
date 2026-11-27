import base64
import struct
import tempfile
import unittest
from pathlib import Path

from font_catalog import font_catalog, name_records
from windows_reader import installed_faces


def name_table(entries):
    records, strings = bytearray(), bytearray()
    for key, language, text in entries:
        data = text.encode("utf-16-be")
        records.extend(struct.pack(">6H", 3, 1, language, key, len(data), len(strings)))
        strings.extend(data)
    return struct.pack(">3H", 0, len(entries), 6 + len(records)) + records + strings


class FontCatalogTests(unittest.TestCase):
    def test_variable_family_native_coordinates_named_weights_and_file_face(self):
        # GDI full names can identify instances whose raw "name" table belongs to
        # the base. Condensed instances must keep wdth but get their own weight labels.
        axes = [(b"wght", 10, 400, 950), (b"wdth", 50, 100, 125)]
        instances = [(256, 400, 100, 6), (257, 695, 100, 260),
                     (258, 400, 75, 0xffff), (259, 695, 75, 0xffff)]
        header = struct.pack(">I6H", 0x10000, 16, 2, 2, 20, len(instances), 14)
        data = header + b"".join(struct.pack(">4s3i2H", tag, low<<16, mid<<16, high<<16, 0, 256)
                                  for tag, low, mid, high in axes)
        data += b"".join(struct.pack(">HHiiH", name, 0, w<<16, width<<16, ps)
                         for name, w, width, ps in instances)
        names = [(4, "Example Regular"), (6, "ExampleVF"), (256, "Regular"), (257, "Heavy"),
                 (258, "Condensed"), (259, "Heavy Condensed"), (260, "ExampleVF-Heavy")]
        row = {"family": "Example", "full": "Example Heavy Condensed", "styleName": "Heavy Condensed",
               "weight": 400, "italic": False, "digits": True, "chinese": True, "_path": "/sample.ttf",
               "nameTable": base64.b64encode(name_table([(k, 0x409, s) for k, s in names])),
               "fvarTable": base64.b64encode(data)}
        face, = font_catalog([row])[0]["faces"]
        self.assertEqual((face["postscript"], face["_filePostscript"], face["aliases"]), ("", "ExampleVF", []))
        self.assertEqual((face["weightMin"], face["weightDefault"], face["weightMax"]), (10, 400, 950))
        self.assertEqual((face["weight"], face["axisValues"]), (695, {"wdth": 75}))
        self.assertEqual(face["namedWeights"], [{"weight": 400, "name": "Condensed"},
                                                {"weight": 695, "name": "Heavy Condensed"}])
        named = font_catalog([{**row, "full":"Example Heavy", "styleName":"Heavy"}])[0]["faces"][0]
        self.assertEqual(named["postscript"], "ExampleVF-Heavy")
        native = font_catalog([{**row, "coordinates": {str(int.from_bytes(b"wght", "big")): 625}}])[0]["faces"][0]
        self.assertEqual(native["weight"], 625)
        truncated = font_catalog([{**row, "fvarTable": base64.b64encode(data[:-1])}])[0]["faces"][0]
        self.assertNotIn("weightMin", truncated)

    def test_chinese_label_aliases_and_separate_face_coverage(self):
        family = [(1, 0x409, "Example"), (16, 0x804, "范例"), (16, 0x404, "範例")]
        def row(weight, name, numeric):
            table = name_table(family + [(4, 0x409, name), (4, 0x404, "範例字面"), (6, 0x409, name.replace(" ", "-"))])
            return {"family": "Example", "full": name, "weight": weight, "italic": False,
                    "digits": numeric, "chinese": True, "nameTable": base64.b64encode(table)}

        regular, bold = row(400, "Example Regular", True), row(700, "Example Bold", False)
        regular.update(_path="C:/Windows/Fonts/example.ttc", _index=0)
        item, = font_catalog([bold, regular, regular])
        self.assertEqual((item["family"], item["label"], item["aliases"]), ("Example", "範例", ["范例"]))
        first, second = item["faces"]
        self.assertEqual(first["postscript"], "Example-Regular")
        self.assertEqual(first["aliases"], ["範例字面"])
        self.assertEqual((first["_path"], first["_index"]), (regular["_path"], 0))
        self.assertTrue(first["digits"])
        self.assertFalse(second["digits"])
        self.assertTrue(second["chinese"])
        self.assertNotIn("nameTable", first)

    def test_truncated_name_table_keeps_native_names(self):
        raw = name_table([(1, 0x404, "範例")])[:-1]
        self.assertEqual(name_records(base64.b64encode(raw)), [])
        row = {"family": "English", "full": "English Regular", "postscript": "English-Regular",
               "weight": 400, "italic": False, "digits": True, "chinese": False}
        item, = font_catalog([row])
        self.assertEqual(item["label"], "English")
        self.assertEqual(item["faces"][0]["postscript"], row["postscript"])

    def test_exact_installed_collection_index_and_ambiguous_files(self):
        head = b"same-head"
        names = [b"first-name", b"other-name"]
        sfnt_size = 12 + 2 * 16
        offsets = (20, 20 + sfnt_size)
        data = bytearray(b"ttcf" + struct.pack(">4I", 0x10000, 2, *offsets))
        tables = bytearray()
        for name in names:
            data.extend(struct.pack(">4sH6x", b"OTTO", 2))
            for tag, value in ((b"head", head), (b"name", name)):
                start = 20 + 2 * sfnt_size + len(tables)
                data.extend(struct.pack(">4s4xII", tag, start, len(value)))
                tables.extend(value)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "font.ttc")
            path.write_bytes(data + tables)
            indexed = installed_faces([path])
            self.assertEqual([indexed[head, name] for name in names], [(str(path), 0), (str(path), 1)])
            copy = Path(tmp, "duplicate.ttc")
            copy.write_bytes(path.read_bytes())
            self.assertIsNone(installed_faces([path, copy])[head, names[0]])
