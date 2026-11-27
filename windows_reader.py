"""Native Windows browser-window and font operations for the desktop workspace."""

import base64
import ctypes
import os
import struct
from ctypes import wintypes
from pathlib import Path

from font_catalog import font_catalog


def close_login_browser(process):
    """Ask the interactive Chrome instance we launched to close its browser windows."""
    if not process or os.name != "nt":
        return False
    if process.poll() is not None:
        return True
    args = process.args
    if (not isinstance(args, (tuple, list)) or not args
            or Path(args[0]).name.lower() not in ("chrome.exe", "msedge.exe")
            or not any(arg.startswith("--user-data-dir=") and Path(arg.partition("=")[2]).name == "browser-profile"
                       for arg in args[1:]) or "--new-window" not in args):
        return False
    kernel = ctypes.windll.kernel32
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD)]
    name = ctypes.create_unicode_buffer(32768)
    length = wintypes.DWORD(len(name))
    if not kernel.QueryFullProcessImageNameW(int(process._handle), 0, name, ctypes.byref(length)):
        return False
    if os.path.normcase(name.value) != os.path.normcase(os.path.abspath(args[0])):
        return False

    user = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetWindow.restype = wintypes.HWND
    user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    requested = False

    @callback
    def close_window(hwnd, _):
        nonlocal requested
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != process.pid or not user.IsWindowVisible(hwnd) or user.GetWindow(hwnd, 4):  # GW_OWNER
            return True
        window_class = ctypes.create_unicode_buffer(64)
        user.GetClassNameW(hwnd, window_class, len(window_class))
        if window_class.value == "Chrome_WidgetWin_1" and process.poll() is None:
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == process.pid and user.PostMessageW(hwnd, 0x0010, 0, 0):  # WM_CLOSE
                requested = True
        return True

    user.EnumWindows(close_window, 0)
    return requested or process.poll() is not None


def registered_paths():
    import winreg

    key_name = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
    roots = ((winreg.HKEY_CURRENT_USER, Path(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts")),
             (winreg.HKEY_LOCAL_MACHINE, Path(os.environ["WINDIR"], "Fonts")))
    paths = set()
    for hive, directory in roots:
        try:
            with winreg.OpenKey(hive, key_name) as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    _, value, kind = winreg.EnumValue(key, i)
                    if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                        path = directory / os.path.expandvars(value)
                        if path.suffix.lower() in (".ttf", ".otf", ".ttc", ".otc") and not path.drive.startswith("\\\\"):
                            paths.add(path)
        except OSError:
            continue
    return paths


def installed_faces(paths):
    """Index only the head/name tables so GDI can identify the exact file and collection index."""
    faces = {}
    for path in paths:
        try:
            with path.open("rb") as font:
                header = font.read(12)
                offsets = (0,)
                if header[:4] == b"ttcf":
                    count = struct.unpack_from(">I", header, 8)[0]
                    if not 0 < count <= 1024:
                        continue
                    offsets = struct.unpack(f">{count}I", font.read(count * 4))
                for index, offset in enumerate(offsets):
                    font.seek(offset)
                    signature, count = struct.unpack(">4sH6x", font.read(12))
                    if signature not in (b"\x00\x01\x00\x00", b"OTTO", b"true") or not 0 < count <= 512:
                        continue
                    directory = list(struct.iter_unpack(">4s4xII", font.read(count * 16)))
                    tables = {}
                    for tag, start, length in directory:
                        if tag in (b"head", b"name") and 0 < length <= 2_000_000:
                            font.seek(start)
                            contents = font.read(length)
                            if len(contents) == length:
                                tables[tag] = contents
                    if b"head" in tables and b"name" in tables:
                        pair = (tables[b"head"], tables[b"name"])
                        # Two different installed files may advertise the same font.
                        faces[pair] = None if pair in faces else (str(path), index)
        except (OSError, struct.error, ValueError):
            continue
    return faces


def windows_fonts():
    class LogFont(ctypes.Structure):
        _fields_ = [(name, wintypes.LONG) for name in ("height", "width", "angle", "orientation", "weight")]
        _fields_ += [(name, ctypes.c_ubyte) for name in
                     ("italic", "underline", "strike", "charset", "out", "clip", "quality", "pitch")]
        _fields_ += [("family", wintypes.WCHAR * 32)]

    class EnumFont(ctypes.Structure):
        _fields_ = [("font", LogFont), ("full", wintypes.WCHAR * 64),
                    ("style", wintypes.WCHAR * 32), ("script", wintypes.WCHAR * 32)]

    callback = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.POINTER(EnumFont), ctypes.c_void_p,
                                 wintypes.DWORD, wintypes.LPARAM)
    gdi = ctypes.windll.gdi32
    gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    gdi.EnumFontFamiliesExW.argtypes = [wintypes.HDC, ctypes.POINTER(LogFont),
                                        callback, wintypes.LPARAM, wintypes.DWORD]
    gdi.CreateFontIndirectW.argtypes = [ctypes.POINTER(LogFont)]
    gdi.CreateFontIndirectW.restype = wintypes.HFONT
    gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi.SelectObject.restype = wintypes.HGDIOBJ
    gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi.GetFontData.argtypes = [wintypes.HDC, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    gdi.GetFontData.restype = wintypes.DWORD
    gdi.GetTextFaceW.argtypes = [wintypes.HDC, ctypes.c_int, wintypes.LPWSTR]
    gdi.GetGlyphIndicesW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int,
                                     ctypes.POINTER(wintypes.WORD), wintypes.DWORD]
    gdi.GetGlyphIndicesW.restype = wintypes.DWORD

    def selected_table(dc, tag):
        tag = int.from_bytes(tag, "little")
        size = gdi.GetFontData(dc, tag, 0, None, 0)
        if 0 < size <= 2_000_000:
            buf = ctypes.create_string_buffer(size)
            if gdi.GetFontData(dc, tag, 0, buf, size) == size:
                return buf.raw
        return b""

    families, faces = set(), {}

    @callback
    def family_name(entry, metrics, kind, param):
        name = entry.contents.font.family
        if name and not name.startswith("@"):
            families.add(name)
        return 1

    @callback
    def face_name(entry, metrics, kind, param):
        record = entry.contents
        log = record.font
        if log.family and not log.family.startswith("@"):
            key = (log.family, record.full, log.weight, bool(log.italic))
            faces.setdefault(key, (LogFont.from_buffer_copy(log), record.style))
        return 1

    probe = "0123456789訂閱人數"
    rows = []
    dc = gdi.CreateCompatibleDC(None)
    if not dc:
        return []
    try:
        installed = installed_faces(registered_paths())
        query = LogFont()
        query.charset = 1  # DEFAULT_CHARSET includes local per-user fonts.
        gdi.EnumFontFamiliesExW(dc, ctypes.byref(query), family_name, 0, 0)
        for family in sorted(families):
            query.family = family
            gdi.EnumFontFamiliesExW(dc, ctypes.byref(query), face_name, 0, 0)
        for (family, full, weight, italic), (log, style_name) in faces.items():
            handle = gdi.CreateFontIndirectW(ctypes.byref(log))
            if not handle:
                continue
            previous = gdi.SelectObject(dc, handle)
            try:
                if not previous or previous == ctypes.c_void_p(-1).value:
                    continue
                selected = ctypes.create_unicode_buffer(32)
                if not gdi.GetTextFaceW(dc, len(selected), selected) or selected.value.casefold() != family.casefold():
                    continue
                glyphs = (wintypes.WORD * len(probe))()
                ok = gdi.GetGlyphIndicesW(dc, probe, len(probe), glyphs, 1) == len(probe)
                row = {"family": family, "full": full, "weight": max(1, min(weight or 400, 1000)), "italic": italic,
                       "styleName": style_name,
                       "digits": ok and all(g not in (0, 0xFFFF) for g in glyphs[:10]),
                       "chinese": ok and all(g not in (0, 0xFFFF) for g in glyphs[10:])}
                os2 = selected_table(dc, b"OS/2")
                if len(os2) >= 6:
                    native_weight = struct.unpack_from(">H", os2, 4)[0]
                    if 1 <= native_weight <= 1000:
                        row["weight"] = native_weight
                fvar = selected_table(dc, b"fvar")
                if fvar and len(fvar) <= 256_000:
                    row["fvarTable"] = base64.b64encode(fvar).decode("ascii")
                    if 1 <= weight <= 1000:
                        row["instanceWeight"] = weight
                names = selected_table(dc, b"name")
                if names:
                    row["nameTable"] = base64.b64encode(names).decode("ascii")
                    location = installed.get((selected_table(dc, b"head"), names))
                    if location:
                        row["_path"], row["_index"] = location
                rows.append(row)
            finally:
                if previous and previous != ctypes.c_void_p(-1).value:
                    gdi.SelectObject(dc, previous)
                gdi.DeleteObject(handle)
    finally:
        gdi.DeleteDC(dc)
    return font_catalog(rows)
