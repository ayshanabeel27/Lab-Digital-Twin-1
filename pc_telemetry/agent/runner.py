"""The agent's main loop.

Every sample_interval_s (5 s) a telemetry sample goes into the local outbox.
Every send_interval_s (15 s) the outbox is flushed: status events first, in
order, then telemetry in batches. Every heartbeat_interval_s (30 s) a
heartbeat reports liveness plus session/usage state. Heartbeats are not
buffered: a heartbeat that cannot be delivered is simply missed, which is
exactly what lets the server mark the PC unreachable.

When the server cannot be reached, data stays in the outbox and the next
attempt waits 5, 10, 20 ... up to 300 s. A rejected API key (401/403) waits
the maximum and logs an error each time, without discarding data.

OS events (sleep, wake, shutdown, lock, unlock, logon, logoff) come from the
Windows service (service.py) through handle_event(). Before sleep or
shutdown the agent tries to deliver the event straight away with a short
timeout, because the machine may be gone a second later; if that fails the
event stays queued and is sent after wake or the next boot.
"""
import logging
import threading
import time
from datetime import datetime, timezone

from . import __version__
from .collector import system_info
from .sender import SendError

log = logging.getLogger("labtwin.runner")

BACKOFF_MIN_S = 5.0
BACKOFF_MAX_S = 300.0
MAX_BATCHES_PER_FLUSH = 20
URGENT_TIMEOUT_S = 3.0
EVENT_TYPES = ("sleep", "wake", "shutdown", "lock", "unlock", "logon", "logoff", "agent_start", "agent_stop")


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


class AgentRunner:
    def __init__(self, config, *, collector, outbox, sender, session, clock=time.monotonic):
        self.config = config
        self.collector = collector
        self.outbox = outbox
        self.sender = sender
        self.session = session
        self.clock = clock
        self.stop_event = threading.Event()
        self._send_lock = threading.Lock()
        self._backoff = 0.0
        self._last_sample_at = None
        now = clock()
        self.next_sample = now
        self.next_flush = now
        self.next_heartbeat = now

    # Events ----------------------------------------------------------------
    def handle_event(self, event_type: str, details: dict | None = None):
        """Queue an OS event; called from the service's control handler thread."""
        if event_type not in EVENT_TYPES:
            log.warning("Ignoring unknown event %s", event_type)
            return
        body = {"computer_id": self.config.computer_id, "timestamp": utc_now_iso(), "event_type": event_type}
        if details:
            body["details"] = details
        self.outbox.put("status", body)
        log.info("Event: %s", event_type)
        if event_type in ("sleep", "shutdown", "agent_stop"):
            self.flush_status(timeout=URGENT_TIMEOUT_S, wait_for_lock=URGENT_TIMEOUT_S)
        elif event_type == "wake":
            # Counters jumped while asleep: start fresh rates, and report soon.
            self.collector.reset_baseline()
            self._last_sample_at = None
            now = self.clock()
            self._backoff = 0.0
            self.next_sample = now + self.config.sample_interval_s
            self.next_flush = self.next_heartbeat = now
        else:
            # Session changes: send the next heartbeat right away so the dashboard updates.
            self.next_heartbeat = self.next_flush = self.clock()

    # Steps -----------------------------------------------------------------
    def sample(self):
        now = self.clock()
        gap_limit = max(60.0, 6 * self.config.sample_interval_s)
        if self._last_sample_at is not None and now - self._last_sample_at > gap_limit:
            # A long gap without a wake event (e.g. console mode across sleep):
            # rates over that gap would be meaningless, so restart the baseline.
            log.info("Sampling gap of %.0f s; resetting counters", now - self._last_sample_at)
            self.collector.reset_baseline()
            self._last_sample_at = now
            return
        self._last_sample_at = now
        try:
            self.outbox.put("telemetry", self.collector.collect())
        except Exception:
            log.exception("Collecting a sample failed")

    def flush_status(self, timeout=None, wait_for_lock=-1) -> bool:
        """Send queued status events in order. Returns False if delivery must be retried."""
        if not self._send_lock.acquire(timeout=wait_for_lock):
            return False
        try:
            for item_id, body in self.outbox.peek("status", 100):
                try:
                    self.sender.status_event(body, timeout=timeout)
                except SendError as e:
                    if e.retry or e.auth:
                        self._fail(e)
                        return False
                    log.error("Dropping status event the server will not accept: %s (%s)", body, e)
                self.outbox.delete([item_id])
            return True
        finally:
            self._send_lock.release()

    def flush_telemetry(self) -> bool:
        with self._send_lock:
            for _ in range(MAX_BATCHES_PER_FLUSH):
                batch = self.outbox.peek("telemetry", self.config.max_batch)
                if not batch:
                    return True
                try:
                    try:
                        self.sender.send_samples([s for _, s in batch])
                    except SendError as e:
                        if e.retry or e.auth:
                            raise
                        self._send_individually(batch, e)
                        continue
                except SendError as e:
                    self._fail(e)
                    return False
                self.outbox.delete([i for i, _ in batch])
            return True

    def _send_individually(self, batch, error):
        """A batch was refused as invalid: send one at a time so only bad samples are dropped."""
        log.warning("Batch refused (%s); retrying %d sample(s) one by one", error, len(batch))
        for item_id, sample in batch:
            try:
                self.sender.send_samples([sample])
            except SendError as e:
                if e.retry or e.auth:
                    raise
                log.error("Dropping sample the server will not accept (%s): %s", e, sample.get("timestamp"))
            self.outbox.delete([item_id])

    def heartbeat(self):
        state = self.session.read()
        body = {
            "computer_id": self.config.computer_id,
            "timestamp": utc_now_iso(),
            "power_state": "awake",
            "agent_version": __version__,
            **state,
        }
        try:
            resp = self.sender.heartbeat(body)
        except SendError as e:
            log.warning("Heartbeat not delivered: %s", e)
            return False
        threshold = (resp.get("config") or {}).get("idle_threshold_s")
        if isinstance(threshold, (int, float)) and threshold > 0:
            self.session.idle_threshold_s = float(threshold)
        return True

    def _fail(self, e: SendError):
        self._backoff = BACKOFF_MAX_S if e.auth else min(BACKOFF_MAX_S, max(BACKOFF_MIN_S, self._backoff * 2))
        level = logging.ERROR if e.auth else logging.WARNING
        log.log(level, "%s; %d item(s) kept, retrying in %.0f s", e, self.outbox.count(), self._backoff)

    def flush(self):
        ok = self.flush_status() and self.flush_telemetry()
        if ok:
            self._backoff = 0.0
        delay = self._backoff or self.config.send_interval_s
        self.next_flush = self.clock() + delay

    # Loop ------------------------------------------------------------------
    def tick(self):
        """Run whatever is due. Returns seconds until the next thing is due."""
        now = self.clock()
        if now >= self.next_sample:
            self.sample()
            self.next_sample = max(self.next_sample + self.config.sample_interval_s, now)
        if now >= self.next_heartbeat:
            self.heartbeat()
            self.next_heartbeat = now + self.config.heartbeat_interval_s
        if now >= self.next_flush:
            self.flush()
        return max(0.0, min(self.next_sample, self.next_heartbeat, self.next_flush) - self.clock())

    def run(self):
        log.info("Agent %s starting for %s (%s)", __version__, self.config.computer_id, self.config.api_base)
        try:
            info = system_info()
        except Exception:
            log.exception("Reading system information failed")
            info = None
        self.handle_event("agent_start", info)
        while not self.stop_event.is_set():
            try:
                wait = self.tick()
            except Exception:
                log.exception("Unexpected error in the agent loop")
                wait = self.config.sample_interval_s
            self.stop_event.wait(wait)
        log.info("Agent stopped; %d item(s) left in the outbox", self.outbox.count())

    def stop(self, event_type="agent_stop"):
        """Stop the loop. event_type is 'shutdown' when Windows is shutting down."""
        self.handle_event(event_type)
        self.stop_event.set()
