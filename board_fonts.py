"""Expose only the installed face and glyphs used by the local counter."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import secrets
import struct
import threading

GLYPHS = "0123456789,訂閱人數"


def effective_weight(face, weight):
    if "weightMin" in face:
        return min(face["weightMax"], max(face["weightMin"], weight))
    return face["weight"]


def face_rank(face, weight):
    value = effective_weight(face, weight)
    if 400 <= weight <= value <= 500:
        group = 0
    elif (weight <= 500 and value <= weight) or (weight > 500 and value >= weight):
        group = 1
    else:
        group = 2
    other_axes = sum(tag != "wght" for tag in face.get("axisValues", {}))
    return face["italic"], group, abs(value - weight), abs(face["weight"] - weight), "weightMin" in face, other_axes


class BoardFonts:
    def __init__(self, catalog):
        self.catalog = []
        self.families, self.faces, self.files = {}, {}, {}
        self.asset_lock = threading.Lock()
        for entry in catalog:
            family = {**entry, "faces": []}
            self.catalog.append(family)
            self.families[family["family"].casefold()] = family
            for name in (family["label"], *family["aliases"]):
                self.families.setdefault(name.casefold(), family)
            for native in entry["faces"]:
                face = {key: value for key, value in native.items() if not key.startswith("_")}
                if native.get("_path"):
                    url = "/board-font/" + secrets.token_urlsafe(16)
                    self.files[url] = (native["_path"], native.get("_index"),
                                       native.get("_filePostscript", face["postscript"]), face["full"])
                    face["url"] = url
                family["faces"].append(face)
                for name in face["aliases"]:
                    self.faces.setdefault(name.casefold(), (family, face))
                for name in (face["full"], face["postscript"]):
                    if name:
                        self.faces[name.casefold()] = (family, face)

    def selected(self, style, *, title=False):
        name = style["font"]
        if title:
            mode = style["titleMode"]
            if (mode == "hide" or mode == "auto" and style["template"] != "plate"
                    or not style["titleText"].strip()):
                return None
            name = style["titleFont"] or name
        name = name.casefold()
        family = self.families.get(name)
        direct = self.faces.get(name)
        if direct and (not family or family["family"].casefold() != name and name in
                       (direct[1]["postscript"].casefold(), direct[1]["full"].casefold())):
            family, face = direct
        elif not family or not family["faces"]:
            return None
        else:
            pin = (style.get("fontVariant") or "").casefold() if not title or not style["titleFont"] else ""
            face = next((item for item in family["faces"] if pin and pin in
                         (item["postscript"].casefold(), item["full"].casefold())), None)
            if not face:
                face = min(family["faces"], key=lambda item: face_rank(item, style["weight"]))
        return {**face, "family": family["family"], "label": family["label"],
                "effectiveWeight": effective_weight(face, style["weight"])}

    def asset(self, url, title=None):
        file = self.files.get(url)
        if file:
            # Concurrent editor/OBS requests must not parse a large collection twice.
            with self.asset_lock:
                glyphs = GLYPHS if title is None else "".join(sorted(set(title)))
                return board_glyphs(*file, glyphs=glyphs)
        return None


@lru_cache(maxsize=12)
def board_glyphs(filename, index, postscript, full="", *, glyphs=GLYPHS):
    from fontTools import subset
    from fontTools.ttLib import TTFont
    try:
        with Path(filename).open("rb") as source:
            header = source.read(12)
        indices = [index or 0]
        if index is None and header[:4] == b"ttcf":
            count = struct.unpack(">I", header[8:12])[0]
            indices = range(min(count, 512))
        number = None
        full_match = None
        for candidate in indices:
            with TTFont(filename, fontNumber=candidate, lazy=True) as font:
                records = [(r.nameID, r.toUnicode()) for r in font["name"].names if r.nameID in (4, 6)]
                if (6, postscript) in records:
                    number = candidate
                    break
                if (4, full) in records:
                    full_match = candidate
        if number is None:
            number = full_match
        if number is not None:
            with TTFont(filename, fontNumber=number, lazy=True, recalcTimestamp=False) as font:
                # The local web view receives a preview subset only where embedding and subsetting are allowed.
                if "OS/2" not in font or font["OS/2"].fsType & 0x302:
                    return None
                options = subset.Options()
                options.name_IDs += [0, 7, 8, 9, 11, 13, 14]
                subsetter = subset.Subsetter(options)
                subsetter.populate(text=glyphs)
                subsetter.subset(font)
                buffer = BytesIO()
                font.flavor = "woff"
                font.save(buffer)
                return buffer.getvalue()
    except Exception:
        # An unsupported, removed or corrupt installed font cannot prevent other faces from loading.
        return None
