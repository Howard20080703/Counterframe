"""Turn native face metadata into a bilingual family list, without shipping fonts."""

import base64
import math
import struct


def clean(value):
    return isinstance(value, str) and 0 < len(value) <= 160 and value.isprintable()


def has_han(text):
    return any("\u3400" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff" for c in text)


def name_records(encoded, *, variable=False):
    if not encoded:
        return []
    table = base64.b64decode(encoded)
    if len(table) < 6:
        return []
    _, count, strings = struct.unpack_from(">3H", table)
    if strings < 6 + count * 12 or strings > len(table):
        return []
    records = []
    for platform, encoding, language, key, length, offset in struct.iter_unpack(">6H", table[6:6 + count * 12]):
        if key not in (1, 2, 4, 6, 16, 17, 21, 22) and not (variable and key >= 256):
            continue
        if length > 640 or strings + offset + length > len(table):
            continue
        if platform == 0 or platform == 3 and encoding in (0, 1, 10):
            codec = "utf-16-be"
        elif platform == 1:
            codec = {0: "mac_roman", 1: "shift_jis", 2: "big5", 25: "gb18030"}.get(encoding)
        else:
            codec = None
        if not codec:
            continue
        try:
            text = table[strings + offset:strings + offset + length].decode(codec).strip()
        except UnicodeError:
            continue
        if clean(text):
            # Prefer Taiwan, Hong Kong, Macau, then other Chinese language records.
            rank = 4
            if platform == 3:
                rank = {0x404: 0, 0xC04: 1, 0x1404: 1}.get(language, 2 if language & 0x3FF == 4 else 4)
            elif platform == 1 and language in (19, 33):
                rank = 1 if language == 19 else 2
            records.append((key, rank, text))
    return records


def variation_metadata(row, names):
    """Read native coordinates and named instances from the small OpenType fvar table."""
    if not row.get("fvarTable"):
        return {}
    table = base64.b64decode(row["fvarTable"])
    if len(table) < 16:
        return {}
    version, offset, _, axes, stride, instances, size = struct.unpack_from(">I6H", table)
    data_end = offset + axes * stride
    if (version != 0x10000 or offset < 16 or not 1 <= axes <= 64 or stride < 20 or size < 4 + axes * 4
            or data_end + instances * size > len(table)):
        return {}
    tags, bounds = [], []
    for i in range(axes):
        tag, low, default, high = struct.unpack_from(">4s3i", table, offset + i * stride)
        if not all(0x20 <= byte <= 0x7e for byte in tag) or not low <= default <= high:
            return {}
        tags.append(tag.decode("ascii"))
        bounds.append((low / 65536, default / 65536, high / 65536))
    if len(set(tags)) != len(tags):
        return {}
    defaults = [d for _, d, _ in bounds]
    by_id, style_ids = {}, set()
    style_name = (row.get("styleName") or "").casefold()
    for key, rank, name in sorted(names, key=lambda item: item[1]):
        by_id.setdefault(key, name)
        if style_name and name.casefold() == style_name:
            style_ids.add(key)
    points = list(defaults)
    instances_by_name = []
    matched_instance = False
    result = {}
    for n in range(instances):
        start = data_end + n * size
        name_id, = struct.unpack_from(">H", table, start)
        values = [v / 65536 for v in struct.unpack_from(f">{axes}i", table, start + 4)]
        if any(not low <= v <= high for v, (low, _, high) in zip(values, bounds)):
            continue
        if name_id in by_id:
            instances_by_name.append((by_id[name_id], values))
        if name_id in style_ids:
            matched_instance = True
            points = list(values)
            if size >= 6 + axes * 4:
                ps_id, = struct.unpack_from(">H", table, start + 4 + axes * 4)
                if ps_id != 0xffff and ps_id in by_id:
                    result["_instancePostscript"] = by_id[ps_id]
    native = row.get("coordinates", {})
    for i, (tag, (low, _, high)) in enumerate(zip(tags, bounds)):
        key = str(int.from_bytes(tag.encode("ascii"), "big"))
        value = native.get(key)
        if value is None and tag == "wght" and not matched_instance:
            value = row.get("instanceWeight")
        if isinstance(value, (int, float)) and low <= value <= high:
            points[i] = value
    coordinates = {tag: val for tag, val, default in zip(tags, points, defaults) if val != default}
    if "wght" in tags:
        i = tags.index("wght")
        low, default, high = bounds[i]
        minimum, maximum = math.ceil(low), math.floor(high)
        if 1 <= low and high <= 1000 and minimum < maximum:
            weights = {}
            for name, values in instances_by_name:
                if all(math.isclose(v, points[j], rel_tol=.0001, abs_tol=.0001)
                       for j, v in enumerate(values) if j != i):
                    weights.setdefault(round(values[i]), name)
            result.update(weight=min(maximum, max(minimum, round(points[i]))),
                          weightMin=minimum, weightDefault=round(default), weightMax=maximum,
                          namedWeights=[{"weight": w, "name": weights[w]} for w in sorted(weights)
                                        if minimum <= w <= maximum])
            coordinates.pop("wght", None)
        else:
            # Old Apple GX fonts such as Skia use a multiplier, not CSS weights.
            # Preserve its native coordinate explicitly, including the default.
            coordinates["wght"] = points[i]
            result["weight"] = row.get("traitWeight", row["weight"])
    if coordinates:
        result["axisValues"] = coordinates
    return result


def font_catalog(rows):
    families = {}
    for row in rows:
        family = row["family"]
        if not clean(family):
            continue
        names = name_records(row.get("nameTable"), variable=bool(row.get("fvarTable")))
        full_names = [s for key, _, s in names if key == 4]
        ps_names = [s for key, _, s in names if key == 6]
        full = row.get("full") or next(iter(full_names), family)
        postscript = row.get("postscript") or next((s for s in ps_names if s.isascii()), next(iter(ps_names), ""))
        variation = variation_metadata(row, names)
        instance_ps = variation.pop("_instancePostscript", None)
        if row.get("fvarTable") and not row.get("postscript"):
            # GDI can return the base variable name table for every named instance.
            postscript = instance_ps or (postscript if full in full_names else "")
        aliases = sorted(set(full_names + ps_names) - {full, postscript}, key=str.casefold)
        if row.get("fvarTable") and (full not in full_names or postscript not in ps_names):
            aliases = []  # those aliases refer to the base face, not this instance
        face = {"postscript": postscript, "full": full, "aliases": aliases, "weight": row["weight"],
                "italic": row["italic"], "digits": row["digits"], "chinese": row["chinese"]}
        style_name = row.get("styleName") or next((s for key, _, s in names if key in (2, 17, 22)), "")
        if clean(style_name):
            face["styleName"] = style_name
        face.update(variation)
        if row.get("_path"):
            face["_path"] = row["_path"]
            if row.get("fvarTable"):
                face["_filePostscript"] = next((s for s in ps_names if s.isascii()), postscript)
            if "_index" in row:
                face["_index"] = row["_index"]
        item = families.setdefault(family, {"family": family, "aliases": set(), "faces": {}, "labels": []})
        item["faces"].setdefault((postscript, full, face["weight"], face["italic"]), face)
        for key, rank, text in names:
            if key in (1, 16, 21):
                item["aliases"].add(text)
                if has_han(text):
                    item["labels"].append((rank, key != 16, text != family, text))

    result = []
    for item in families.values():
        family = item["family"]
        label = min(item["labels"])[-1] if item["labels"] else family
        faces = sorted(item["faces"].values(), key=lambda f: (f["italic"], f["weight"], f["full"]))
        result.append({"family": family, "label": label, "aliases": sorted(item["aliases"] - {family, label}, key=str.casefold),
                       "faces": faces})
    return sorted(result, key=lambda item: (item["label"].casefold(), item["family"]))
