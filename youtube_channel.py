"""Resolve user-supplied YouTube channel links using public link metadata."""

import http.client
import re
import ssl
import sys
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "studio.youtube.com"}


class ChannelError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def https_connection(host):
    ca = "/etc/ssl/cert.pem" if sys.platform == "darwin" and Path("/etc/ssl/cert.pem").is_file() else None
    return http.client.HTTPSConnection(host, timeout=8, context=ssl.create_default_context(cafile=ca))


def channel_reference(value):
    raw = value.strip() if isinstance(value, str) else ""
    if CHANNEL_ID.fullmatch(raw):
        return raw
    if not raw or len(raw) > 2048 or not raw.isprintable() or "\\" in raw:
        return None
    if raw.startswith(("@", "/")):
        raw = "https://www.youtube.com/" + raw.removeprefix("/")
    elif "://" not in raw:
        raw = "https://" + raw
    try:
        url = urlsplit(raw)
        if url.scheme != "https" or url.netloc.lower() not in HOSTS:
            return None
        parts = url.path.strip("/").split("/")
        if parts[0] == "channel" and len(parts) > 1 and CHANNEL_ID.fullmatch(parts[1]):
            return parts[1]
        handle = unicodedata.normalize("NFC", unquote(parts[0], errors="strict"))
    except (ValueError, UnicodeError):
        return None
    if (url.netloc.lower() != "studio.youtube.com" and handle.startswith("@") and 1 < len(handle) <= 101
            and all(unicodedata.category(ch)[0] in "LMN" or ch in "_.-·" for ch in handle[1:])):
        return handle
    return None


class ChannelLinks(HTMLParser):
    channel = None

    def handle_starttag(self, tag, attrs):
        if tag != "link" or self.channel:
            return
        attrs = dict(attrs)
        rel = (attrs.get("rel") or "").lower().split()
        href = attrs.get("href") or ""
        if "canonical" in rel:
            match = re.fullmatch(r"https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})/?", href)
        elif "alternate" in rel and attrs.get("type") == "application/rss+xml":
            match = re.fullmatch(r"https://www\.youtube\.com/feeds/videos\.xml\?channel_id=(UC[A-Za-z0-9_-]{22})", href)
        else:
            return
        if match:
            self.channel = match[1]


def resolve(value):
    ref = channel_reference(value)
    if not ref:
        raise ChannelError(400, "請貼上 YouTube 頻道網址、@帳號代碼或 UC 開頭的頻道 ID。")
    if not ref.startswith("@"):
        return ref
    conn = https_connection("www.youtube.com")
    try:
        # Only the normalized handle leaves the computer. Never forward cookies or share parameters.
        conn.request("GET", "/@" + quote(ref[1:], safe=""), headers={
            "Accept": "text/html", "Accept-Encoding": "identity", "User-Agent": "Counterframe/2.0.1"})
        response = conn.getresponse()
        if response.status in (404, 410):
            raise ChannelError(404, "YouTube 找不到這個頻道，請確認 @帳號代碼。")
        if response.status == 200 and response.headers.get_content_type() == "text/html":
            parser = ChannelLinks()
            deadline = time.monotonic() + 7
            # YouTube sometimes places its canonical link after large inline scripts.
            for _ in range(64):
                chunk = response.read(65536)
                if not chunk or time.monotonic() >= deadline:
                    break
                parser.feed(chunk.decode("utf-8", "replace"))
                if parser.channel:
                    return parser.channel
    except (OSError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    raise ChannelError(503, "目前無法向 YouTube 確認帳號代碼。請稍後重試，或貼上 UC 開頭的頻道 ID。")
