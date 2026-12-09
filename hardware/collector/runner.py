"""Main loop: read each sensor on its own interval, queue the reading, and
deliver the queue to the server every few seconds with backoff when it fails.

A sensor that fails is still reported, with null values and a
data_quality_status, so the dashboard can tell "sensor down" from "no data".
"""
import logging
import threading
import time
from datetime import datetime, timezone

from .sender import SendError
from .timesync import clock_synchronized

log = logging.getLogger("labtwin.collector")
FLUSH_INTERVAL_S = 10.0
BACKOFF_MIN_S, BACKOFF_MAX_S = 5.0, 300.0
FLUSH_LIMIT = 500


class Source:
    """A sensor plus where its readings go."""

    def __init__(self, name, endpoint, reader, interval_s):
        self.name, self.endpoint, self.reader, self.interval_s = name, endpoint, reader, interval_s
        self.next_due = 0.0


class CollectorRunner:
    def __init__(self, config, sources, outbox, sender, *, clock=time.monotonic, now=None, time_check=None):
        self.config = config
        self.sources = sources
        self.outbox = outbox
        self.sender = sender
        self.clock = clock
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.time_check = time_check or clock_synchronized
        self.stop_event = threading.Event()
        self.next_flush = clock()
        self._backoff = 0.0
        self._time_state = "unchecked"

    def _time_ok(self) -> bool:
        if not self.config.require_time_sync:
            return True
        state = self.time_check()
        if state != self._time_state:
            if state is False:
                log.warning("System clock not synchronised yet (no NTP); holding readings until it is")
            elif state is None:
                log.warning("Cannot check clock synchronisation (no timedatectl); timestamps are trusted as-is")
            else:
                log.info("System clock synchronised")
            self._time_state = state
        return state is not False

    def read_due(self):
        now = self.clock()
        due = [s for s in self.sources if now >= s.next_due]
        if not due or not self._time_ok():
            for s in due:
                s.next_due = now + min(s.interval_s, 10)
            return
        for s in due:
            s.next_due = now + s.interval_s
            try:
                reading = s.reader.read()
            except Exception:
                log.exception("Reading %s failed", s.name)
                continue
            reading["timestamp"] = self.now().isoformat()
            self.outbox.put(s.endpoint, reading)

    def flush(self):
        try:
            for item_id, endpoint, body in self.outbox.peek(FLUSH_LIMIT):
                try:
                    self.sender.post(endpoint, body)
                except SendError as e:
                    if e.retry or e.auth:
                        raise
                    log.error("Server refused a reading, dropped: %s (%s)", e, body)
                self.outbox.delete(item_id)
            self._backoff = 0.0
            self.next_flush = self.clock() + FLUSH_INTERVAL_S
        except SendError as e:
            self._backoff = BACKOFF_MAX_S if e.auth else min(BACKOFF_MAX_S, max(BACKOFF_MIN_S, self._backoff * 2))
            log.log(logging.ERROR if e.auth else logging.WARNING, "%s; %d reading(s) kept, retry in %.0f s",
                    e, self.outbox.count(), self._backoff)
            self.next_flush = self.clock() + self._backoff

    def tick(self) -> float:
        self.read_due()
        if self.clock() >= self.next_flush:
            self.flush()
        nxt = min([s.next_due for s in self.sources] + [self.next_flush])
        return max(0.0, nxt - self.clock())

    def run(self):
        log.info("Collector running: %s", ", ".join(s.name for s in self.sources) or "no sources enabled")
        while not self.stop_event.is_set():
            try:
                wait = self.tick()
            except Exception:
                log.exception("Unexpected error in the collector loop")
                wait = 5.0
            self.stop_event.wait(wait)
        for s in self.sources:
            close = getattr(s.reader, "close", None)
            if close:
                close()
        log.info("Collector stopped; %d reading(s) left in the outbox", self.outbox.count())
