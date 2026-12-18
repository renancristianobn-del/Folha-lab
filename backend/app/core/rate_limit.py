"""Sliding-window rate limiter protecting authentication endpoints against brute-force.

Note for multi-instance deployments: this limiter uses process-local memory.
Before horizontally scaling to multiple backend workers/replicas, replace or back
this interface with a shared store (e.g., Redis or PostgreSQL advisory table).
"""

import time
from collections import defaultdict, deque
from threading import Lock


class LoginRateLimiter:
    """In-memory sliding-window tracker for failed login attempts.

    Tracks attempts across three complementary scopes:
    - `(client_ip, email)`: blocks targeted brute-force from a single source.
    - `email`: blocks distributed brute-force rotating IPs against one account.
    - `client_ip`: blocks password spraying across many accounts from one IP.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, bucket: deque[float], window_seconds: int, now: float) -> None:
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def check_allowed(
        self,
        *,
        client_ip: str,
        email: str,
        max_attempts: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)` without recording a new failure."""
        now = time.monotonic()
        normalized_email = email.lower()
        pair_key = f"pair:{client_ip}:{normalized_email}"
        email_key = f"email:{normalized_email}"
        ip_key = f"ip:{client_ip}"
        email_cap = max_attempts * 2
        ip_cap = max_attempts * 4

        with self._lock:
            for key, cap in ((pair_key, max_attempts), (email_key, email_cap), (ip_key, ip_cap)):
                bucket = self._attempts[key]
                self._prune(bucket, window_seconds, now)
                if len(bucket) >= cap:
                    retry_after = max(1, int(window_seconds - (now - bucket[0])))
                    return False, retry_after

            return True, 0

    def record_failure(
        self,
        *,
        client_ip: str,
        email: str,
        window_seconds: int,
    ) -> None:
        """Record a failed login attempt across pair, email, and IP buckets."""
        now = time.monotonic()
        normalized_email = email.lower()
        keys = (
            f"pair:{client_ip}:{normalized_email}",
            f"email:{normalized_email}",
            f"ip:{client_ip}",
        )

        with self._lock:
            for key in keys:
                self._prune(self._attempts[key], window_seconds, now)
                self._attempts[key].append(now)

    def record_success(self, *, client_ip: str, email: str) -> None:
        """Reset pair and email failure counters upon valid authentication."""
        normalized_email = email.lower()
        with self._lock:
            self._attempts.pop(f"pair:{client_ip}:{normalized_email}", None)
            self._attempts.pop(f"email:{normalized_email}", None)

    def reset(self) -> None:
        """Clear all rate-limit buckets (used by automated test isolation)."""
        with self._lock:
            self._attempts.clear()


login_rate_limiter = LoginRateLimiter()
