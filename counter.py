"""Counterframe 的本機訂閱數看板。"""

import argparse
import base64
import errno
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager, ExitStack
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qsl
from board_fonts import BoardFonts
from font_catalog import font_catalog
import hidden_studio
from instagram_counter import Account, InstagramCounter
import youtube_channel

ROOT = Path(__file__).resolve().parent
if getattr(sys, "frozen", False) and sys.platform == "darwin":
    ROOT = Path(sys.executable).resolve().parents[1]
ASSETS = {"/desktop": "overlay.html", "/board": "board.html", "/board/instagram": "board.html",
          **{"/" + name: name for name in ("board.js", "board-view.js", "board.css", "studio.css", "studio-links.js", "studio-locale.js", "instagram-workspace.js", "brand.svg", "settings.js")}}
DEFAULT_INTERFACE = {"theme": "system", "language": "system"}
GOOGLE_ACCOUNT_CHOOSER = "https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fmyaccount.google.com%2F"
DEFAULT_STYLE = {"font": "", "fontVariant": "", "ink": "#ffffff", "paper": "#008000",
                 "borderColor": "#696969", "border": 0, "height": 72, "icon": "people", "template": "float",
                 "inkFill": "solid", "paperFill": "solid", "inkEnd": "#80e8c5", "paperEnd": "#193c56",
                 "opacity": 100, "paperOpacity": 100, "shadowStrength": 100,
                 "inkAngle": 90, "paperAngle": 90, "weight": 700, "outline": 0, "outlineColor": "#183833",
                 "motion": "roll", "duration": 450, "fitMode": "shrink",
                 "titleMode": "auto", "titleText": "訂閱人數", "titleFont": "", "titleScale": 21}
MAX_BODY = 1024 * 1024


def build_reader():
    if getattr(sys, "frozen", False):
        return ROOT.parent / "MacOS" / "CounterframeReader"
    source = ROOT / "Reader.swift"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    folder = Path(tempfile.gettempdir()) / f"counterframe-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise RuntimeError("編譯快取資料夾的擁有者或權限異常。")
    binary = folder / f"reader-{digest}"
    if not binary.is_file():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            output = Path(temp) / "reader"
            subprocess.run(["/usr/bin/xcrun", "swiftc", "-O", "-module-cache-path",
                            str(folder / "modules"), str(source), "-o", str(output)], check=True)
            os.replace(output, binary)
    return binary


def valid_title(text):
    # Keep natural spaces and joiners used by many scripts and emoji, but exclude
    # line breaks, control characters, bidi overrides and unpaired surrogates.
    return (isinstance(text, str) and len(text) <= 80
            and all(ch.isprintable() or unicodedata.category(ch) == "Zs" or ch in "\u200c\u200d" for ch in text))


def valid_style(values):
    if not isinstance(values, dict) or values.keys() - DEFAULT_STYLE.keys():
        return False
    for key, value in values.items():
        if key in ("ink", "paper", "borderColor", "inkEnd", "paperEnd", "outlineColor"):
            if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
                return False
        elif key in ("inkFill", "paperFill"):
            if value not in ("solid", "gradient"):
                return False
        elif key == "weight":
            if type(value) is not int or not 1 <= value <= 1000:
                return False
        elif key in ("opacity", "paperOpacity", "shadowStrength"):
            if type(value) is not int or not 0 <= value <= 100:
                return False
        elif key == "fitMode":
            if value not in ("shrink", "contain"):
                return False
        elif key == "titleMode":
            if value not in ("auto", "show", "hide"):
                return False
        elif key == "titleText":
            if not valid_title(value):
                return False
        elif key == "motion":
            if value not in ("roll", "fade", "none"):
                return False
        elif key in ("border", "height", "inkAngle", "paperAngle", "outline", "duration", "titleScale"):
            low, high = {"border": (0, 96), "height": (16, 400), "inkAngle": (0, 360),
                         "paperAngle": (0, 360), "outline": (0, 8), "duration": (100, 1200),
                         "titleScale": (10, 100)}[key]
            if type(value) is not int or not low <= value <= high:
                return False
        elif key in ("font", "fontVariant", "titleFont"):
            if not isinstance(value, str) or len(value) > 160 or (value and not value.isprintable()):
                return False
        elif key == "template":
            if value not in ("float", "plate", "classic"):
                return False
        elif key == "icon" and value not in ("", "people"):
            match = isinstance(value, str) and re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", value)
            if not match or len(value) > 350000:
                return False
            try:
                image = base64.b64decode(match[2], validate=True)
            except ValueError:
                return False
            valid = {"png": image.startswith(b"\x89PNG\r\n\x1a\n"), "jpeg": image.startswith(b"\xff\xd8\xff"),
                     "webp": image.startswith(b"RIFF") and image[8:12] == b"WEBP"}
            if not valid[match[1]] or len(image) > 256 * 1024:
                return False
    return True


def preset_shadow(template):
    return 100 if template == "float" else 0


def read_style(path, initial):
    if path:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if valid_style(saved):
                # Before these controls existed, each board was fully opaque
                # and only the transparent preset applied a shadow.
                template = saved.get("template", initial["template"])
                return {**initial, "opacity": 100, "paperOpacity": 100,
                        "shadowStrength": preset_shadow(template), **saved}, True
        except (OSError, ValueError):
            pass
    return initial, False


def merge_style(current, changes):
    style = {**current, **changes}
    if style["template"] != current["template"] and "shadowStrength" not in changes:
        style["shadowStrength"] = preset_shadow(style["template"])
    return style


def preferences_path():
    if os.environ.get("COUNTERFRAME_DATA_DIR"):
        return Path(os.environ["COUNTERFRAME_DATA_DIR"]) / "style.json"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / "Library" / "Application Support"
    return base / "Counterframe" / "style.json"


def revision(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return '"' + hashlib.sha256(encoded).hexdigest() + '"'


def write_preference(path, value):
    if not path:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def valid_shortcut(value):
    if not isinstance(value, dict) or value.keys() != {"channel", "label"}:
        return False
    channel, label = value["channel"], value["label"]
    return (isinstance(channel, str) and isinstance(label, str)
            and (channel == "" and label == "" or youtube_channel.CHANNEL_ID.fullmatch(channel)
                 and (label == "" or len(label) <= 160 and label.startswith("@") and label.isprintable())))


def valid_interface(value):
    return (isinstance(value, dict) and value.keys() == DEFAULT_INTERFACE.keys()
            and value["theme"] in ("system", "light", "dark")
            and value["language"] in ("system", "zh-Hant", "en"))


def process_running(pid):
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() != 87  # ERROR_INVALID_PARAMETER: PID gone
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class Board:
    def __init__(self, style_path=None):
        self.lock = threading.Lock()
        self.style_path = style_path
        self.style, self.style_saved = read_style(style_path, DEFAULT_STYLE.copy())
        self.shortcut_path = style_path.with_name("shortcut.json") if style_path else None
        self.interface_path = style_path.with_name("interface.json") if style_path else None
        self.interface = DEFAULT_INTERFACE.copy()
        self.shortcut = None
        if style_path:
            try:
                interface = json.loads(self.interface_path.read_text(encoding="utf-8"))
                if valid_interface(interface):
                    self.interface = interface
            except (OSError, ValueError):
                pass
            try:
                shortcut = json.loads(self.shortcut_path.read_text(encoding="utf-8"))
                if valid_shortcut(shortcut):
                    self.shortcut = shortcut
            except (OSError, ValueError):
                pass
        self.style_revision = revision([self.style_saved, self.style])
        self.instagram = InstagramCounter(self.lock)
        self.instagram_style_path = style_path.with_name("instagram-style.json") if style_path else None
        self.instagram_style, self.instagram_style_saved = read_style(
            self.instagram_style_path, dict(self.style, titleText="追蹤人數"))
        self.instagram_style_revision = revision([self.instagram_style_saved, self.instagram_style])
        self.shortcut_revision = revision(self.shortcut)
        self.interface_revision = revision(self.interface)
        self.reader = None
        self.profile_lock = threading.Lock()
        self.worker = None
        self.signin_process = None
        self.profile = style_path.with_name("browser-profile") if style_path else None
        self.reset()

    def save_style(self, changes):
        style = merge_style(self.style, changes)
        write_preference(self.style_path, style)
        self.style, self.style_saved = style, True
        self.style_revision = revision([True, style])

    def save_shortcut(self, value):
        write_preference(self.shortcut_path, value)
        self.shortcut, self.shortcut_revision = value, revision(value)

    def save_instagram_style(self, changes):
        style = merge_style(self.instagram_style, changes)
        write_preference(self.instagram_style_path, style)
        self.instagram_style, self.instagram_style_saved = style, True
        self.instagram_style_revision = revision([True, style])

    def save_interface(self, value):
        write_preference(self.interface_path, value)
        self.interface, self.interface_revision = value, revision(value)

    def reset(self):
        reader, self.reader = self.reader, None
        if reader:
            reader.set()
        self.direct = None
        self.last_read = self.last_event = 0
        self.count = self.manual_updated = None
        self.finish_signin = threading.Event()
        self.source_revision = '"' + secrets.token_hex(16) + '"'

    def snapshot(self):
        direct = self.direct.copy() if self.direct else None
        active = self.manual_updated is not None
        if direct:
            age = time.monotonic() - self.last_read
            active = self.count is not None and age < (2 if direct["status"] == "unstable" else 8)
            if direct["status"] == "live" and not active:
                direct["status"] = "waiting"
            if self.reader and time.monotonic() - self.last_event > 8:
                direct["status"] = "error"
                active = False
            direct["canSignIn"] = direct["status"] in ("signin", "waiting", "error", "unsupported")
        return {"count": self.count if active else None, "active": active, "direct": direct,
                "manualUpdated": self.manual_updated, "sourceRevision": self.source_revision,
                "style": self.style.copy(), "styleSaved": self.style_saved}

    def connect(self, channel, signin=False, retry=False):
        if (not signin and not retry and self.direct and self.direct["channel"] == channel and self.reader
                and self.direct["status"] != "error"
                and time.monotonic() - self.last_event <= 8):
            return
        self.reset()
        self.reader = threading.Event()
        self.direct = {"channel": channel, "status": "opening_signin" if signin else "searching"}
        self.last_event = time.monotonic()
        self.worker = threading.Thread(target=self.follow, args=(channel, self.reader, signin, self.finish_signin), daemon=True)
        self.worker.start()

    def attach_saved_channel(self):
        if not self.shortcut or not self.shortcut["channel"]:
            return
        channel = self.shortcut["channel"]
        with self.lock:
            try:
                self.connect(channel)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                self.direct = {"channel": channel, "status": "error"}

    def open_google_login(self, browser):
        if sys.platform == "darwin":
            # LaunchServices activates this new profile's Chrome instance, even when
            # the user has a different Chrome process or desktop in the foreground.
            pid = int(subprocess.check_output(
                [build_reader(), "--open-google-login", browser, str(self.profile), GOOGLE_ACCOUNT_CHOOSER],
                stderr=subprocess.DEVNULL, timeout=30))
            if not 0 < pid <= 0x7fffffff:
                raise ValueError("invalid login browser PID")
            self.signin_process = None
            return pid
        self.signin_process = subprocess.Popen([browser, f"--user-data-dir={self.profile}", "--no-first-run",
                                                "--no-default-browser-check", "--disable-background-mode",
                                                "--new-window", GOOGLE_ACCOUNT_CHOOSER],
                                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL)
        return self.signin_process.pid

    def close_google_login(self, pid):
        if sys.platform == "darwin":
            result = subprocess.run([build_reader(), "--close-google-login", str(pid), str(self.profile)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4)
            return result.returncode == 0
        if sys.platform == "win32" and self.signin_process and self.signin_process.pid == pid:
            from windows_reader import close_login_browser
            return close_login_browser(self.signin_process)
        return False

    def follow(self, channel, stop, signin, finish):
        def emit(event):
            with self.lock:
                if self.reader is stop:
                    self.observe(event)

        # A cancelled reader must flush Chromium and release its profile before the
        # next source (including an interactive Google login) can open that profile.
        with self.profile_lock:
            try:
                if stop.is_set():
                    return
                if not self.profile or self.profile.is_symlink():
                    raise ValueError("invalid Counterframe browser profile")
                marker = self.profile.with_name("signin-pid.json")
                try:
                    pid = json.loads(marker.read_text(encoding="ascii"))
                    if type(pid) is not int or not 0 < pid <= 0x7fffffff:
                        raise ValueError("invalid login process")
                except FileNotFoundError:
                    pid = None

                def login_running():
                    if self.signin_process:
                        return self.signin_process.poll() is None
                    return pid is not None and process_running(pid)

                if signin and not login_running():
                    browser = hidden_studio.browser_executable()
                    if not browser:
                        emit({"status": "unavailable"})
                        return
                    self.profile.mkdir(parents=True, mode=0o700, exist_ok=True)
                    pid = self.open_google_login(browser)
                    write_preference(marker, pid)
                login_status = "signing_in"
                close_started = None
                while login_running():
                    if finish.is_set() and close_started is None and not stop.is_set():
                        close_started = time.monotonic()
                        try:
                            requested = self.close_google_login(pid)
                        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                            requested = False
                        login_status = "closing_signin" if requested else "close_login_manually"
                    if close_started is not None and time.monotonic() - close_started > 12:
                        login_status = "close_login_manually"
                    emit({"status": login_status})
                    if stop.wait(1):
                        return
                self.signin_process = None
                marker.unlink(missing_ok=True)
                if not stop.is_set():
                    emit({"status": "searching"})
                    hidden_studio.run(channel, self.profile, emit, stop)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                emit({"status": "error"})
            finally:
                with self.lock:
                    if self.reader is stop:
                        self.reader = self.count = None
                        if self.direct["status"] not in ("signin", "unavailable", "unsupported", "error"):
                            self.direct["status"] = "error"

    def observe(self, event):
        self.last_event = time.monotonic()
        status, count = event.get("status"), event.get("count")
        if status not in ("searching", "signin", "signing_in", "closing_signin", "close_login_manually",
                          "unavailable", "unsupported", "waiting", "live", "unstable", "error"):
            status = "error"
        if status == "live":
            if isinstance(count, str) and re.fullmatch(r"0|[1-9][0-9]{0,14}", count):
                self.count, self.last_read = count, time.monotonic()
            else:
                status = "error"
        if status not in ("live", "unstable"):
            self.count = None
        self.direct["status"] = status


def exact_count(value):
    if not isinstance(value, str) or len(value) > 100:
        return None
    value = value.strip().translate(str.maketrans("０１２３４５６７８９，", "0123456789,"))
    # Studio may put each rolling glyph on a separate line when copied.
    glyphs = value.splitlines()
    if len(glyphs) > 1 and all(re.fullmatch(r"[0-9,]", glyph.strip()) for glyph in glyphs):
        value = "".join(glyph.strip() for glyph in glyphs)
    if re.fullmatch(r"0|[1-9][0-9]{0,14}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,4}", value):
        return value.replace(",", "")
    return None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, value, mime="application/json"):
        body = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        self.send_header("X-Counterframe", "local-board")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Counterframe-Protocol", "4")
        if self.path == "/api/health":
            self.send_header("X-Counterframe-Resolver", "1")
            self.send_header("X-Counterframe-Desktop", "3.3")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def allowed(self, writing=False):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host:
            return False
        if not writing:
            return True
        # Browser-provided fetch metadata survives a rewritten Origin header.
        site = self.headers.get("Sec-Fetch-Site")
        if site is not None:
            return site == "same-origin"
        return self.headers.get("Origin") == "http://" + host

    def private(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return False
        entry = cookies.get("cf_desktop")
        return bool(entry and re.fullmatch("[A-Za-z0-9_-]{43}", entry.value)
                    and secrets.compare_digest(entry.value, self.server.session_key))

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {})
        path, _, query = self.path.partition("?")
        if path.startswith("/launch/"):
            candidate = path[len("/launch/"):]
            if not re.fullmatch("[A-Za-z0-9_-]{43}", candidate) or not secrets.compare_digest(candidate, self.server.launch_key):
                return self.send(404, {})
            self.send_response(303)
            self.send_header("Location", "/desktop")
            self.send_header("Set-Cookie", f"cf_desktop={self.server.session_key}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/board-font/"):
            fonts = self.server.fonts
            title = None
            if query:
                try:
                    (key, title), = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                                              errors="strict", max_num_fields=1)
                except ValueError:
                    return self.send(404, {})
                if key != "title" or not valid_title(title) or not title.strip():
                    return self.send(404, {})
            if not self.private():
                board = self.server.board
                with board.lock:
                    for style in (board.style, board.instagram_style):
                        selected = fonts.selected(style, title=title is not None)
                        if (selected and selected.get("url") == path
                                and (title is None or title == style["titleText"])):
                            break
                    else:
                        return self.send(404, {})
            body = fonts.asset(path, title)
            return self.send(200, body, "font/woff") if body else self.send(404, {})
        public = ("/board", "/board/instagram", "/board.css", "/board-view.js", "/board.js",
                  "/api/health", "/api/output", "/api/output/instagram")
        if path not in public and not self.private():
            return self.send(404, {})
        if path in ("/desktop", "/board", "/board/instagram", "/api/health", "/api/state",
                    "/api/state/instagram", "/api/output", "/api/output/instagram"):
            self.server.last_client = time.monotonic()
        if path == "/api/health":
            return self.send(200, {"app": "Counterframe", "protocol": 4})
        if path in ("/api/state", "/api/output", "/api/state/instagram", "/api/output/instagram"):
            board = self.server.board
            with board.lock:
                if path.endswith("/instagram"):
                    ig = board.instagram.snapshot()
                    active = ig["status"] == "live"
                    data = {"instagram": ig, "active": active, "count": ig["count"] if active else None,
                            "style": board.instagram_style, "styleSaved": board.instagram_style_saved,
                            "styleRevision": board.instagram_style_revision}
                else:
                    data = board.snapshot()
                    data["styleRevision"] = board.style_revision
                if path.startswith("/api/output"):
                    data = {key: data[key] for key in ("active", "count", "style")}
                else:
                    data.update(shortcut=board.shortcut if path == "/api/state" else None,
                                interface=board.interface, interfaceRevision=board.interface_revision,
                                shortcutRevision=board.shortcut_revision, platform=sys.platform)
            data["fontFace"] = self.server.fonts.selected(data["style"])
            data["titleFontFace"] = self.server.fonts.selected(data["style"], title=True)
            return self.send(200, data)
        if path == "/api/fonts":
            return self.send(200, {"fonts": self.server.fonts.catalog})
        name = ASSETS.get(path)
        if not name:
            return self.send(404, {})
        try:
            body = (ROOT / name).read_bytes()
        except FileNotFoundError:
            return self.send(404, {})
        mime = {".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".svg": "image/svg+xml"}[Path(name).suffix]
        self.send(200, body, mime + "; charset=utf-8")

    def can_change_source(self, board):
        expected = self.headers.get("If-Match")
        if expected == board.source_revision:
            return True
        self.send(412 if expected else 428, {"error": "另一個工作台已更新來源。請核對目前的看板後再操作。"})
        return False

    def do_POST(self):
        if not self.allowed(writing=True) or not self.private():
            return self.send(403, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send(400, {})
        limit = 6144 if self.path in ("/api/instagram/connect", "/api/instagram/disconnect") else MAX_BODY
        if not 0 <= size <= limit:
            return self.send(413, {})
        body = self.rfile.read(size)
        board = self.server.board
        if self.path in ("/api/instagram/connect", "/api/instagram/disconnect"):
            try:
                payload = json.loads(body)
                account = None
                if self.path.endswith("/connect"):
                    account = Account.parse(payload)
                elif payload != {}:
                    raise ValueError
            except (UnicodeError, ValueError, RecursionError):
                return self.send(400, {"error": "請確認登入類型、權杖及 Instagram 帳號 ID。"})
            with board.lock:
                expected = self.headers.get("If-Match")
                if expected != board.instagram.revision:
                    return self.send(412 if expected else 428, {"error": "請重新載入 Instagram 連線狀態。"})
                board.instagram.connect(account)
                saved_revision = board.instagram.revision
            return self.send(200, {"ok": True, "revision": saved_revision})
        if self.path == "/api/manual":
            try:
                data = json.loads(body)
                count = exact_count(data.get("count")) if isinstance(data, dict) else None
            except (UnicodeError, ValueError):
                count = None
            if count is None:
                return self.send(400, {"error": "請貼上完整整數，例如 10,362。"})
            with board.lock:
                if not self.can_change_source(board):
                    return
                board.reset()
                board.count, board.manual_updated = count, int(time.time() * 1000)
            return self.send(200, {"ok": True})
        if self.path in ("/api/manual/stop", "/api/direct/stop"):
            with board.lock:
                if not self.can_change_source(board):
                    return
                if ((self.path == "/api/manual/stop" and board.manual_updated is not None) or
                        (self.path == "/api/direct/stop" and board.direct)):
                    board.reset()
            return self.send(200, {"ok": True})
        if self.path == "/api/background/resume":
            with board.lock:
                if board.manual_updated is not None:
                    return self.send(200, {"ok": True})
                target = board.direct["channel"] if board.direct else (board.shortcut or {}).get("channel")
                if not target:
                    return self.send(409, {"error": "請先在工作台設定頻道。"})
                try:
                    board.connect(target)
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    return self.send(503, {"error": "無法啟動訂閱數讀取工具。"})
            return self.send(200, {"ok": True})
        if self.path == "/api/direct/finish-signin":
            with board.lock:
                if not self.can_change_source(board):
                    return
                if not board.finish_signin.is_set():
                    if not board.direct or board.direct["status"] != "signing_in":
                        return self.send(409, {"error": "目前沒有等待完成的登入。"})
                    board.finish_signin.set()
                    board.observe({"status": "closing_signin"})
            return self.send(200, {"ok": True})
        if self.path == "/api/direct/signin":
            with board.lock:
                if not self.can_change_source(board):
                    return
                if not board.direct or not board.snapshot()["direct"]["canSignIn"]:
                    return self.send(409, {"error": "目前無需開啟登入視窗。"})
                board.connect(board.direct["channel"], signin=True)
            return self.send(200, {"ok": True})
        if self.path in ("/api/resolve-channel", "/api/direct/start"):
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeError):
                payload = None
            try:
                channel = youtube_channel.resolve(payload.get("channel") if isinstance(payload, dict) else None)
            except youtube_channel.ChannelError as error:
                return self.send(error.status, {"error": str(error)})
            if self.path == "/api/resolve-channel":
                return self.send(200, {"channel": channel})
            with board.lock:
                if not self.can_change_source(board):
                    return
                try:
                    retry = bool(board.direct and board.direct["status"] in ("signin", "error", "unavailable", "unsupported", "waiting"))
                    board.connect(channel, retry=retry)
                except (OSError, RuntimeError, subprocess.SubprocessError, webbrowser.Error):
                    return self.send(503, {"error": "無法啟動背景讀取。請確認此電腦已安裝 Chrome 或 Edge。"})
            return self.send(200, {"ok": True})
        if self.path in ("/api/style", "/api/instagram/style", "/api/shortcut", "/api/interface"):
            try:
                update = json.loads(body)
            except (ValueError, UnicodeError):
                return self.send(400, {})
            name = "instagram_style" if self.path == "/api/instagram/style" else self.path.rsplit("/", 1)[1]
            valid, save = {"style": (valid_style, board.save_style),
                           "instagram_style": (valid_style, board.save_instagram_style),
                           "shortcut": (valid_shortcut, board.save_shortcut),
                           "interface": (valid_interface, board.save_interface)}[name]
            if not valid(update):
                return self.send(400, {})
            with board.lock:
                current = getattr(board, name + "_revision")
                expected = self.headers.get("If-Match")
                if expected is None:
                    return self.send(428, {"error": "請重新整理工作台以載入最新設定。"})
                if expected != current:
                    return self.send(412, {"error": "另一個工作台已更新設定。請先載入最新設定。"})
                try:
                    save(update)
                except OSError:
                    return self.send(500, {"error": "無法儲存本機設定。"})
                saved_revision = getattr(board, name + "_revision")
            return self.send(200, {"ok": True, "revision": saved_revision})
        return self.send(404, {})


def open_page(url):
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge"):
            if (Path("/Applications") / (app + ".app")).is_dir():
                executable = Path("/Applications") / (app + ".app") / "Contents" / "MacOS" / app
                subprocess.Popen([executable, url], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return
    elif sys.platform == "win32":
        import winreg
        for browser in ("chrome.exe", "msedge.exe"):
            key = r"Software\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + browser
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                            executable, _ = winreg.QueryValueEx(handle, None)
                        if Path(executable).is_file():
                            subprocess.Popen([executable, url], close_fds=True,
                                             creationflags=subprocess.CREATE_BREAKAWAY_FROM_JOB)
                            return
                    except OSError:
                        continue
    raise webbrowser.Error("請安裝 Chrome 或 Edge。")


PORTS = (5091, 5092, 5093)
IDLE_SECONDS = 180


def resume_existing(directory, port):
    # Use the same private controller session as the native launcher.
    if port in PORTS and json.loads((directory / "port.json").read_text()) != port:
        raise RuntimeError("設定資料夾與目前的工作台不符。")
    key = (directory / "control.key").read_text(encoding="ascii")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", key):
        raise RuntimeError("工作台驗證資料無效。")
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/launch/" + key)
        login = connection.getresponse()
        cookies = SimpleCookie(login.getheader("Set-Cookie", ""))
        login.read()
        if login.status != 303 or "cf_desktop" not in cookies:
            raise RuntimeError("無法驗證已開啟的工作台。")
        headers = {"Cookie": "cf_desktop=" + cookies["cf_desktop"].value,
                   "Origin": f"http://127.0.0.1:{port}"}
        connection.request("POST", "/api/background/resume", body=b"{}", headers=headers)
        response = connection.getresponse()
        response.read()
        if response.status == 409:
            return 3
        if response.status != 200:
            raise RuntimeError("無法接回背景服務。")
        return 0
    finally:
        connection.close()


def existing_workspace(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/api/health")
        health = connection.getresponse()
        return (health.status == 200 and health.getheader("X-Counterframe") == "local-board"
                and health.getheader("X-Counterframe-Desktop") == "3.3")
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


@contextmanager
def startup_lock(directory):
    # Serialize discovery and initialization, including between a double-click and CLI launch.
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "startup.lock").open("a+b") as guard:
        guard.seek(0)
        if sys.platform == "win32":
            import msvcrt
            deadline = time.monotonic() + 60
            while True:
                try:
                    msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as error:
                    if error.errno != errno.EACCES or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.15)
        else:
            import fcntl
            fcntl.flock(guard, fcntl.LOCK_EX)
        yield


class WorkspaceServer(ThreadingHTTPServer):
    def server_bind(self):
        if sys.platform == "win32":
            # Windows SO_REUSEADDR can bind a port that another server already owns.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def select_workspace(directory, requested_port):
    ports = list(PORTS) if requested_port is None else [requested_port]
    marker = directory / "port.json"
    if requested_port is None:
        try:
            last = json.loads(marker.read_text(encoding="utf-8"))
            if type(last) is int and last in ports:
                ports.remove(last)
                ports.insert(0, last)
        except (ValueError, OSError):
            pass
    for port in ports:
        if existing_workspace(port):
            return None, port
    if requested_port in PORTS and any(existing_workspace(port) for port in PORTS if port != requested_port):
        raise RuntimeError("工作台已在另一個連接埠運作。請省略 --port 以連至同一個看板。")
    for port in ports:
        try:
            server = WorkspaceServer(("127.0.0.1", port), Handler)
        except OSError as error:
            if error.errno == errno.EADDRINUSE or getattr(error, "winerror", None) in (10013, 10048):
                continue
            raise
        if port in PORTS:
            try:
                write_preference(marker, port)
            except OSError:
                server.server_close()
                raise
        return server, port
    raise RuntimeError("本機連接埠已被占用：" + "、".join(map(str, ports)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="啟動伺服器，不開啟瀏覽器")
    parser.add_argument("--desktop", action="store_true", help="工作台和 OBS 都關閉後自動結束服務")
    parser.add_argument("--background", action="store_true", help="僅啟動已設定頻道的看板服務")
    parser.add_argument("--studio", action="store_true", help="只開啟官方工作室分析總覽")
    parser.add_argument("--port", type=int, help="指定連接埠，預設自動選用 5091 至 5093")
    args = parser.parse_args()
    if args.studio:
        open_page("https://studio.youtube.com/?csr=analytics")
        return
    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("連接埠需介於 1 至 65535。")
    legacy = preferences_path()
    previous = legacy.parent / "studio-desktop-3.2"
    older = legacy.parent / "studio-desktop-3.1"
    directory = legacy.parent / "studio-desktop-3.3"
    if args.port is not None and args.port not in PORTS:
        directory = directory / str(args.port)
        previous = previous / str(args.port)
        older = older / str(args.port)
    with ExitStack() as lifetime:
        with startup_lock(directory):
            if args.port is None and not (directory / "port.json").exists():
                try:
                    old_port = json.loads((previous / "port.json").read_text(encoding="utf-8"))
                    if type(old_port) is int and old_port in PORTS:
                        write_preference(directory / "port.json", old_port)
                except (OSError, ValueError):
                    pass
            server, port = select_workspace(directory, args.port)
            if server is not None:
                lifetime.enter_context(server)
                style = directory / "style.json"
                shortcut = style.with_name("shortcut.json")
                for prior in (previous / "style.json", older / "style.json", legacy.parent / "studio-desktop" / "style.json",
                              legacy.parent / "standalone" / "style.json", legacy):
                    if style.exists() and shortcut.exists():
                        break
                    old = Board(prior)
                    if not style.exists() and old.style_saved:
                        write_preference(style, old.style)
                    if not shortcut.exists() and old.shortcut is not None:
                        write_preference(shortcut, old.shortcut)
                server.board = Board(style)
                if args.background and not (server.board.shortcut and server.board.shortcut["channel"]):
                    return 3
                server.launch_key, server.session_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
                fd, temp_key = tempfile.mkstemp(dir=directory)
                try:
                    with os.fdopen(fd, "w", encoding="ascii") as f:
                        f.write(server.launch_key)
                    os.replace(temp_key, directory / "control.key")
                finally:
                    Path(temp_key).unlink(missing_ok=True)
                if sys.platform == "win32":
                    from windows_reader import windows_fonts
                    server.fonts = BoardFonts(windows_fonts())
                else:
                    rows = json.loads(subprocess.check_output([build_reader(), "--fonts"], timeout=20))
                    server.fonts = BoardFonts(font_catalog(rows))
                    del rows
                server.board.attach_saved_channel()
                server.last_client = time.monotonic()
        if server is None and args.background:
            status = resume_existing(directory, port)
            if status:
                return status
        if sys.stdout:
            print(f"OBS 瀏覽器來源：http://127.0.0.1:{port}/board", flush=True)
        if server is None:
            return 0
        try:
            if args.desktop or args.background:
                server.timeout = 5
                while time.monotonic() - server.last_client < IDLE_SECONDS:
                    server.handle_request()
            else:
                server.serve_forever()
        finally:
            with server.board.lock:
                server.board.reset()
            if server.board.worker:
                server.board.worker.join(10)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit("無法啟動 Counterframe：" + str(error))
