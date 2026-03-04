import time
import sys
from typing import TypeVar, Callable

T = TypeVar("T")
R = TypeVar("R")

class RateLimitedQueue:
    def __init__(self, requests_per_minute: int = 10):
        self.rpm = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute if requests_per_minute > 0 else 0
        self._last_call = 0.0
        self._backoff_until = 0.0
        self._consecutive_errors = 0

    def _wait_if_needed(self):
        now = time.monotonic()
        if now < self._backoff_until:
            wait = self._backoff_until - now
            time.sleep(wait)
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()

    def _handle_rate_limit(self):
        self._consecutive_errors += 1
        backoff = min(2 ** self._consecutive_errors, 300)
        self._backoff_until = time.monotonic() + backoff
        print(f"Rate limited. Backing off {backoff}s...", file=sys.stderr)

    def process_batch(self, items: list[T], fn: Callable[[T], R],
                      progress: bool = False) -> list[R | None]:
        results: list[R | None] = []
        total = len(items)
        for i, item in enumerate(items):
            self._wait_if_needed()
            try:
                result = fn(item)
                results.append(result)
                self._consecutive_errors = 0
                if progress:
                    print(f"  [{i+1}/{total}] Done", file=sys.stderr)
            except Exception as e:
                if "429" in str(e) or "rate" in str(e).lower():
                    self._handle_rate_limit()
                    self._wait_if_needed()
                    try:
                        result = fn(item)
                        results.append(result)
                        self._consecutive_errors = 0
                        continue
                    except Exception:
                        pass
                results.append(None)
                if progress:
                    print(f"  [{i+1}/{total}] Error: {e}", file=sys.stderr)
        return results
