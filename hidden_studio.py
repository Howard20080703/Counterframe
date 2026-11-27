"""Read the channel owner's Studio counter in a dedicated, windowless Chromium."""
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from youtube_channel import CHANNEL_ID


def browser_executable():
    if sys.platform == "win32":
        roots = [os.environ.get(key) for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        apps = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
    elif sys.platform == "darwin":
        roots = ["/Applications", Path.home() / "Applications"]
        apps = ("Google Chrome.app/Contents/MacOS/Google Chrome",
                "Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
    else:
        return None
    for app in apps:
        for root in filter(None, roots):
            path = Path(root) / app
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def studio_url(channel):
    if not CHANNEL_ID.fullmatch(channel):
        raise ValueError("Invalid channel ID")
    query = urlencode(dict(entity_type="CHANNEL", entity_id=channel, time_period="4_weeks", explore_type="SUBSCRIBERS"))
    return f"https://studio.youtube.com/channel/{channel}/analytics/hub_overview/explore?{query}"


def page_status(url, channel):
    address = urlsplit(url)
    if address.scheme != "https":
        return "waiting"
    if address.netloc == "accounts.google.com":
        return "signin"
    paths = (f"/channel/{channel}/analytics/hub_overview/explore",
             f"/channel/{channel}/analytics/tab-overview/period-default/explore")
    query = parse_qs(address.query, keep_blank_values=True)
    if (address.netloc == "studio.youtube.com" and address.path in paths and
            all(query.get(k) == [v] for k, v in
                (("entity_type", "CHANNEL"), ("entity_id", channel), ("explore_type", "SUBSCRIBERS")))):
        return "counter"
    return "waiting"


def is_studio_continuation(current, link, channel):
    """Only the offered compatibility choice on the same exact counter route."""
    if not isinstance(link, str) or page_status(link, channel) != "counter":
        return False
    before, after = urlsplit(current), urlsplit(link)
    if after.path != before.path or after.fragment:
        return False
    query = parse_qs(after.query, keep_blank_values=True)
    choice = query.pop("approve_browser_access", [])
    return len(choice) == 1 and query == parse_qs(before.query, keep_blank_values=True)


# Validate the observed URL again inside the same task that reads the glyphs, in case
# a navigation occurred between CDP commands. Do not inspect any login page DOM.
READ_GLYPHS = r"""(expected => {
  if (location.href !== expected) return null;
  const nodes = [...document.querySelectorAll('#counter.yta-explore-subscribers yta-smooth-counter')]
    .filter(node => node.getClientRects().length);
  if (!nodes.length && document.readyState === 'complete' && !document.querySelector('ytcp-app')) {
    // Recognize Studio's small browser-upgrade notice in place, without returning
    // any account or page text to the service.
    const notice = document.body?.innerText || '';
    const mentionsStudio = /YouTube\s*(Studio|工作室)/i.test(notice);
    const mentionsBrowser = /browser|[瀏浏][覽览]器/i.test(notice);
    const needsUpdate = /updat(e|ing)|upgrade|out.of.date|unsupported|not supported|更新|升[級级]|不支[援持]/i.test(notice);
    if (notice.length < 1600 && mentionsStudio && mentionsBrowser && needsUpdate) {
      const choices = [...document.querySelectorAll('a[href]')].filter(link => {
        if (link.hasAttribute('download') || link.getAttribute('aria-disabled') === 'true' ||
            !link.getClientRects().length || !link.checkVisibility({checkOpacity:true, checkVisibilityCSS:true})) return false;
        const label = link.innerText.normalize('NFKC').toLowerCase().replace(/\s+/g, '');
        return ['直接前往youtube工作室', 'skiptoyoutubestudio'].includes(label);
      });
      if (choices.length !== 1) return 'unsupported';
      const link = choices[0];
      return link.origin === location.origin && link.pathname === location.pathname
        ? {continueToStudio:link.href} : 'unsupported';
    }
  }
  if (nodes.length !== 1) return null;
  const symbols = [...nodes[0].querySelectorAll('.counter-symbol')];
  if (!symbols.length || symbols.length > 19) return null;
  const glyphs = symbols.map(slot => slot.innerText.trim().normalize('NFKC'));
  if (!glyphs.every(g => /^[0-9,]$/.test(g))) return null;
  const text = glyphs.join('');
  return /^(?:0|[1-9][0-9]{0,14}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,4})$/.test(text)
    ? text.replaceAll(',', '') : null;
})"""


class ReaderStopped(Exception):
    pass


class ChromiumPipe:
    """One outstanding command over anonymous pipes inherited only by our browser."""
    def __init__(self, executable, profile, stop, waiting=None):
        self.stop = stop
        self.waiting = waiting
        self.responses = queue.SimpleQueue()
        self.serial = 0
        args = [str(executable), "--headless", "--no-startup-window", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--remote-debugging-pipe", f"--user-data-dir={profile}"]
        inbound, self.write_fd = os.pipe()
        self.read_fd, outbound = os.pipe()
        try:
            if sys.platform == "win32":
                import msvcrt
                handles = [msvcrt.get_osfhandle(fd) for fd in (inbound, outbound)]
                for handle in handles:
                    os.set_handle_inheritable(handle, True)
                info = subprocess.STARTUPINFO()
                info.lpAttributeList = {"handle_list": handles}
                args.append(f"--remote-debugging-io-pipes={handles[0]},{handles[1]}")
                self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, startupinfo=info, close_fds=True,
                                                creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                # Map stdin/stdout to Chromium's fixed descriptors without preexec_fn
                # (unsafe in the threaded service). No command arguments enter shell code.
                self.process = subprocess.Popen(
                    ["/bin/sh", "-c", 'exec 3<&0 4>&1 </dev/null >/dev/null; exec "$@"', "counterframe", *args],
                    stdin=inbound, stdout=outbound, stderr=subprocess.DEVNULL)
        except BaseException:
            os.close(self.write_fd)
            os.close(self.read_fd)
            raise
        finally:
            os.close(inbound)
            os.close(outbound)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        # Only the response to a requested command is enqueued. Unsolicited target
        # events are discarded and never logged or persisted.
        pending = bytearray()
        try:
            while chunk := os.read(self.read_fd, 65536):
                pending.extend(chunk)
                while (end := pending.find(0)) >= 0:
                    msg = json.loads(pending[:end])
                    del pending[:end+1]
                    if "id" in msg:
                        self.responses.put(msg)
                if len(pending) > 1024 * 1024:
                    break
        except (OSError, ValueError):
            pass
        finally:
            os.close(self.read_fd)
            self.responses.put(None)

    def send(self, method, params=None, session=None):
        self.serial += 1
        message = dict(id=self.serial, method=method, params=params or {})
        if session:
            message["sessionId"] = session
        payload = json.dumps(message, separators=(",", ":")).encode() + b"\0"
        while payload:
            payload = payload[os.write(self.write_fd, payload):]

    def call(self, method, params=None, session=None, timeout=5):
        if self.stop.is_set():
            raise ReaderStopped()
        self.send(method, params, session)
        end = time.monotonic() + timeout
        heartbeat = time.monotonic() + 2
        while time.monotonic() < end:
            if self.stop.is_set():
                raise ReaderStopped()
            if self.waiting and time.monotonic() >= heartbeat:
                self.waiting({"status": "waiting"})
                heartbeat = time.monotonic() + 2
            try:
                message = self.responses.get(timeout=0.15)
            except queue.Empty:
                continue
            if message is None or message.get("id") != self.serial or "error" in message:
                raise RuntimeError("Studio browser connection interrupted")
            return message["result"]
        raise TimeoutError("Studio browser timed out")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            if self.process.poll() is None:
                try:
                    self.send("Browser.close")
                except OSError:
                    pass
        finally:
            os.close(self.write_fd)
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)


def _observe(pipe, channel, emit, stop):
    # Own precisely one target. Never list or attach to existing tabs in the profile.
    target = pipe.call("Target.createTarget", {"url": "about:blank"}, timeout=15)["targetId"]
    session = pipe.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
    url = studio_url(channel)
    pipe.call("Page.navigate", {"url": url}, session, timeout=20)
    candidate = None
    followed_choice = False
    retry_after = time.monotonic() + 90
    while not stop.is_set():
        current = pipe.call("Target.getTargetInfo", {"targetId": target})["targetInfo"]["url"]
        status = page_status(current, channel)
        if status == "signin":
            return status
        sample = None
        if status == "counter":
            result = pipe.call("Runtime.evaluate", {"expression": f"{READ_GLYPHS}({json.dumps(current)})",
                                                    "returnByValue": True, "timeout": 2000}, session)
            sample = result["result"].get("value")
            if sample == "unsupported":
                return sample
            if isinstance(sample, dict):
                link = sample.get("continueToStudio")
                if followed_choice or not is_studio_continuation(current, link, channel):
                    return "unsupported"
                followed_choice = True
                candidate = None
                url = link
                emit({"status": "waiting"})
                # Navigate our existing invisible target, including for target="_blank" links.
                pipe.call("Page.navigate", {"url": link}, session, timeout=20)
                retry_after = time.monotonic() + 90
                stop.wait(1)
                continue
        if isinstance(sample, str) and re.fullmatch(r"0|[1-9][0-9]{0,14}", sample):
            emit({"status": "live", "count": sample} if sample == candidate else {"status": "unstable"})
            candidate = sample
            retry_after = time.monotonic() + 90
        else:
            emit({"status": "waiting"})
            candidate = None
            if time.monotonic() >= retry_after:
                pipe.call("Page.navigate", {"url": url}, session, timeout=20)
                retry_after = time.monotonic() + 90
        stop.wait(1)


def run(channel, profile, emit, stop):
    """Publish stable integer samples until stopped; never launch a sign-in window."""
    executable = browser_executable()
    status = "unavailable" if not executable else "error"
    profile = Path(profile)
    if executable and CHANNEL_ID.fullmatch(channel) and profile.name == "browser-profile" and not profile.is_symlink():
        try:
            profile.mkdir(mode=0o700, parents=True, exist_ok=True)
            with ChromiumPipe(executable, profile.resolve(), stop, emit) as pipe:
                status = _observe(pipe, channel, emit, stop) or "waiting"
        except ReaderStopped:
            return
        except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
            status = "error"
    # Release Chromium while waiting for sign-in, an install, or a reconnect click.
    while not stop.is_set():
        emit({"status": status})
        stop.wait(1)
