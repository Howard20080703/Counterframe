"""An in-memory Instagram professional account connection shared by all local views."""

import http.client
import json
import math
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime


@dataclass(frozen=True)
class Account:
    provider: str
    account_id: str
    token: str = field(repr=False)

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or data.keys() - {"provider", "accountId", "token"}:
            raise ValueError("Invalid connection fields")
        provider, account_id, token = data.get("provider"), data.get("accountId", ""), data.get("token")
        if provider not in ("instagram", "facebook") or not isinstance(account_id, str):
            raise ValueError("Invalid provider")
        if (account_id or provider == "facebook") and not re.fullmatch("[0-9]{1,32}", account_id):
            raise ValueError("Invalid account id")
        if not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,2048}", token):
            raise ValueError("Invalid access token")
        return cls(provider, account_id, token)


def poll_delay(headers):
    """Account for both Graph usage headers and an explicit Retry-After."""
    def usage(name):
        try:
            value = json.loads(headers.get(name, "{}"))
            return value if isinstance(value, dict) else {}
        except (ValueError, RecursionError):
            return {}

    advice = headers.get("Retry-After", "")
    try:
        retry = (int(advice) if re.fullmatch("[0-9]{1,12}", advice)
                 else math.ceil(parsedate_to_datetime(advice).timestamp() - time.time()))
    except (TypeError, ValueError, OverflowError, OSError):
        retry = 0
    records = [usage("X-App-Usage")]
    for group in usage("X-Business-Use-Case-Usage").values():
        if isinstance(group, list):
            records.extend(item for item in group if isinstance(item, dict) and item.get("type") == "instagram")
    percent = 0
    for record in records:
        minutes = record.get("estimated_time_to_regain_access")
        if type(minutes) in (int, float) and 0 < minutes < 10**10:
            retry = max(retry, math.ceil(minutes * 60))
        for key in ("call_count", "total_time", "total_cputime"):
            value = record.get(key)
            if type(value) in (int, float):
                percent = max(percent, value)
    return max(retry, 300 if percent >= 90 else 60 if percent >= 75 else 20)


@dataclass(frozen=True)
class Reading:
    code: str = ""
    delay: int = 30
    username: str = ""
    count: str = ""


def read_graph(account):
    host = "graph.facebook.com" if account.provider == "facebook" else "graph.instagram.com"
    path = "/v27.0/" + (account.account_id or "me") + "?fields=username,followers_count"
    connection = http.client.HTTPSConnection(host, timeout=8)
    try:
        connection.request("GET", path, headers={"Authorization": "Bearer " + account.token,
                                                 "Accept": "application/json"})
        response = connection.getresponse()
        delay = poll_delay(response.headers)
        # HTTPSConnection never follows redirects. Never pass through response bodies or errors.
        if 300 <= response.status < 400:
            return Reading("upstream", max(30, delay))
        body = response.read(65_537)
        try:
            data = json.loads(body) if len(body) <= 65_536 else None
        except (ValueError, RecursionError):
            data = None
        data = data if isinstance(data, dict) else {}
        error = data.get("error")
        code = error.get("code") if isinstance(error, dict) else None
        if response.status == 429 or code in (4, 17, 32, 613, 80002, 80004):
            return Reading("rate_limited", delay)
        if response.status == 401 or code in (102, 190):
            return Reading("invalid_token", 0)
        if response.status == 403 or code in (10, 100, 200):
            return Reading("permission", 0)
        if response.status != 200 or error:
            return Reading("upstream", max(30, delay))
        rows = data.get("data")
        if rows is not None:
            data = rows[0] if isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict) else {}
        username, count = data.get("username"), data.get("followers_count")
        if (not isinstance(username, str) or not re.fullmatch("[A-Za-z0-9_.]{1,30}", username)
                or type(count) is not int or not 0 <= count <= 2**53 - 1):
            return Reading("invalid_response", max(30, delay))
        return Reading(delay=delay, username=username, count=str(count))
    except (OSError, http.client.HTTPException):
        return Reading("upstream")
    finally:
        connection.close()


class InstagramCounter:
    """Called under the board lock. Only the worker performs network I/O."""

    def __init__(self, lock):
        self.lock = lock
        self.account = None
        self.revision = self.new_revision()
        self.count = self.username = self.updated = self.code = None
        self.deadline = 0
        self.worker = None
        self.next_poll = {"instagram": 0, "facebook": 0}
        self.backoff = {"instagram": 120, "facebook": 120}

    @staticmethod
    def new_revision():
        return '"' + secrets.token_hex(16) + '"'

    def connect(self, account):
        if account == self.account and self.code not in ("invalid_token", "permission"):
            return
        self.account = account
        self.revision = self.new_revision()
        self.count = self.username = self.updated = self.code = None
        self.deadline = 0
        self.snapshot()

    def snapshot(self):
        now = time.monotonic()
        status, delay = "disconnected", 0
        if self.account:
            delay = max(0, math.ceil(self.next_poll[self.account.provider] - now))
            terminal = self.code in ("invalid_token", "permission")
            if self.worker is None and not delay and not terminal:
                self.worker = threading.Thread(target=self._fetch, args=(self.account, self.revision), daemon=True)
                self.worker.start()
            if terminal:
                delay = 0
            if self.count is None:
                status = "error" if self.code else "connecting"
            else:
                expired = now >= self.deadline or time.time() - self.updated >= 90
                status = "stale" if self.code or expired else "live"
        return {"status": status, "code": self.code, "username": self.username, "count": self.count,
                "updatedAt": self.updated, "retryAfter": delay, "revision": self.revision}

    def _fetch(self, account, revision):
        sample = read_graph(account)
        provider = account.provider
        with self.lock:
            self.worker = None
            delay = sample.delay
            if sample.code == "rate_limited":
                delay = max(delay, self.backoff[provider])
                self.backoff[provider] = min(self.backoff[provider] * 2, 3600)
            elif not sample.code:
                self.backoff[provider] = 120
            # Observe the provider's cooldown even if the user disconnected mid-request.
            self.next_poll[provider] = time.monotonic() + max(delay, 2)
            if self.revision != revision:
                return
            self.code = sample.code or None
            if not self.code:
                self.count, self.username, self.updated = sample.count, sample.username, time.time()
                self.deadline = time.monotonic() + min(delay + 10, 90)
