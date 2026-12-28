"""Short-lived copies of validated public results. No query log or disk cache."""
from collections import OrderedDict
from concurrent.futures import Future
from hashlib import sha256
from threading import Lock
import time


class NetworkUnavailable(ValueError):
    """A transient transport failure, never an authorization or validation failure."""


def key(*parts):
    # The query has already been checked by the caller. Case is significant.
    return sha256(repr(parts).encode("utf-8")).digest()


class MemoryReads:
    """One owner per key. Another provider or library never waits on its I/O."""

    def __init__(self, entries=32, size=8*1024**2, fresh=180, retain=900):
        self.entries = entries
        self.size = size
        self.fresh = fresh
        self.retain = retain
        self.cache = OrderedDict()
        self.pending = {}
        self.lock = Lock()
        self.used = 0

    def _remove(self, k):
        self.used -= len(self.cache.pop(k)[1])

    def _sweep(self):
        now = time.monotonic()
        for k, (checked, _) in list(self.cache.items()):
            if now-checked >= self.retain:
                self._remove(k)
        return now

    def read(self, k, load, *, refresh=False, fallback=True):
        """Return bytes, reused, stale. A confirmed empty response invalidates old results."""
        with self.lock:
            now = self._sweep()
            waiter = self.pending.get(k)
            if waiter is None:
                if not refresh and k in self.cache:
                    checked, data = self.cache[k]
                    if now-checked < self.fresh:
                        self.cache.move_to_end(k)
                        return data, True, False
                self.pending[k] = promise = Future()
        if waiter is not None:
            data, stale = waiter.result(timeout=45)
            return data, True, stale
        try:
            stale = False
            try:
                data = load()
            except NetworkUnavailable:
                with self.lock:
                    self._sweep()
                    if not fallback or k not in self.cache:
                        raise
                    _, data = self.cache[k]
                    stale = True
            if not stale:
                with self.lock:
                    if k in self.cache:
                        self._remove(k)
                    if data and len(data) <= self.size:
                        while self.cache and (len(self.cache) >= self.entries or self.used+len(data) > self.size):
                            self._remove(next(iter(self.cache)))
                        self.cache[k] = time.monotonic(), data
                        self.used += len(data)
            promise.set_result((data, stale))
            return data, stale, stale
        except BaseException as error:
            promise.set_exception(error)
            raise
        finally:
            with self.lock:
                del self.pending[k]
