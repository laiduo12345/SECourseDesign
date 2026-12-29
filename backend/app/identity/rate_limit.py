"""Single-process rolling windows for registration and credential failures."""

from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from threading import Condition
from time import time

from ..config import Settings
from ..errors import Rejected


@dataclass
class Window:
    events: deque[float] = field(default_factory=deque)
    pending: int = 0

    def prune(self, cutoff: float) -> None:
        while self.events and self.events[0] <= cutoff:
            self.events.popleft()


def limited(retry_at: float) -> Rejected:
    return Rejected(
        429, "RATE_LIMITED", "请求超出额度，请稍后再试。", datetime.fromtimestamp(retry_at, UTC)
    )


class RateLimiter:
    def __init__(
        self, settings: Settings, clock: Callable[[], float] = time, max_keys: int = 10000
    ):
        self.settings = settings
        self.clock = clock
        self.max_keys = max_keys
        self.windows: dict[tuple[str, ...], Window] = {}
        self.changed = Condition()
        self.next_cleanup = 0.0

    def _reserve(self, limits: dict[tuple[str, ...], int]) -> list[Window]:
        # Caller holds the condition. A pending password check is not a failure:
        # contenders for the last slot wait until its outcome is known.
        seconds = self.settings.rate_window_seconds
        while True:
            now = self.clock()
            if now >= self.next_cleanup:
                for key, window in list(self.windows.items()):
                    window.prune(now - seconds)
                    if not window.events and not window.pending:
                        del self.windows[key]
                self.next_cleanup = now + min(seconds, 30)

            retry = []
            pending = False
            for key, count in limits.items():
                window = self.windows.get(key)
                if window is None:
                    continue
                window.prune(now - seconds)
                if len(window.events) >= count:
                    retry.append(window.events[0] + seconds)
                elif len(window.events) + window.pending >= count:
                    pending = True
            if retry:
                raise limited(max(retry))
            if not pending:
                # Rejected requests never allocate a key for a new login name.
                missing = sum(key not in self.windows for key in limits)
                if len(self.windows) + missing > self.max_keys:
                    raise limited(self.next_cleanup)
                windows = [self.windows.setdefault(key, Window()) for key in limits]
                for window in windows:
                    window.pending += 1
                return windows
            self.changed.wait()

    def register(self, ip: str) -> None:
        with self.changed:
            (window,) = self._reserve({("register", ip): self.settings.registration_limit})
            window.pending -= 1
            window.events.append(self.clock())

    @contextmanager
    def login(self, ip: str, name: str) -> Iterator[None]:
        key = sha256(name.encode()).hexdigest()
        with self.changed:
            windows = self._reserve(
                {
                    ("login", ip): self.settings.login_ip_limit,
                    ("login", ip, key): self.settings.login_limit,
                }
            )
        failed = False
        try:
            yield
        except Rejected as exc:
            failed = exc.error.code == "INVALID_CREDENTIALS"
            raise
        finally:
            with self.changed:
                now = self.clock()
                for window in windows:
                    window.pending -= 1
                    if failed:
                        window.events.append(now)
                self.changed.notify_all()
