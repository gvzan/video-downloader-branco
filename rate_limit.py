"""Persist only an explicit Instagram Retry-After. No automatic retries or session data."""
from __future__ import annotations

import json
import math
import re
import tempfile
import time
from email.utils import parsedate_to_datetime
from pathlib import Path

_RATE_TEXT = re.compile(
    r"\b(?:http(?: error)?[ :]+|status(?: code)?[ :]+)429\b"
    r"|too many requests|exceeded the rate[- ]limit|rate[- ]limit exceeded",
    re.IGNORECASE,
)


def error_chain(error):
    """Inspect common urllib and yt-dlp wrappers without logging their contents."""
    pending, seen = [error], set()
    while pending and len(seen) < 32:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        yield current
        for name in ("__cause__", "__context__", "cause"):
            nested = getattr(current, name, None)
            if isinstance(nested, BaseException):
                pending.append(nested)
        info = getattr(current, "exc_info", None)
        if isinstance(info, tuple) and len(info) > 1 and isinstance(info[1], BaseException):
            pending.append(info[1])


def _rate_node(error) -> bool:
    return (any(getattr(error, key, None) == 429 for key in ("code", "status", "status_code"))
            or bool(_RATE_TEXT.search(str(error))))


def is_rate_limit(error) -> bool:
    return any(_rate_node(item) for item in error_chain(error))


def retry_after_seconds(error, now: float | None = None) -> float | None:
    now = time.time() if now is None else now
    waits = []
    for item in error_chain(error):
        if not _rate_node(item):
            continue
        saved = getattr(item, "retry_after", None)
        if isinstance(saved, (int, float)) and not isinstance(saved, bool):
            try:
                if math.isfinite(saved) and saved >= 0 and math.isfinite(now + saved):
                    waits.append(saved)
            except OverflowError:
                pass
        for holder in (item, getattr(item, "response", None)):
            headers = getattr(holder, "headers", None)
            if headers is None:
                continue
            value = headers.get("Retry-After") or headers.get("retry-after")
            if not isinstance(value, str):
                continue
            try:
                value = value.strip()
                if re.fullmatch(r"[0-9]+", value):
                    delay = float(value)
                else:
                    date = parsedate_to_datetime(value)
                    if date.tzinfo is None:
                        continue
                    delay = max(0, date.timestamp() - now)
                if math.isfinite(delay) and math.isfinite(now + delay):
                    waits.append(delay)
            except (ValueError, TypeError, OverflowError, OSError):
                continue
    return max(waits) if waits else None


class InstagramCooldown:
    """A server-requested deadline shared by Instagram links and preserved on restart."""
    def __init__(self, path: Path):
        self.path = path
        self.deadline = 0.0

    def remaining(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            value = data["until"]
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                self.deadline = max(self.deadline, float(value))
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            pass
        return math.ceil(max(0, self.deadline - now))

    def record(self, retry_after: float | None, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        self.remaining(now)
        # No invented deadline when the server provides no usable delay.
        if not isinstance(retry_after, (int, float)) or isinstance(retry_after, bool):
            return True
        try:
            if not math.isfinite(retry_after) or retry_after <= 0 or not math.isfinite(now + retry_after):
                return True
        except OverflowError:
            return True
        self.deadline = max(self.deadline, now + retry_after)
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             delete=False) as handle:
                temporary = Path(handle.name)
                json.dump({"until": self.deadline}, handle)
            temporary.replace(self.path)
            return True
        except OSError:
            return False
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
