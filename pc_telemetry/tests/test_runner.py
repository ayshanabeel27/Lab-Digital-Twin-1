from agent.buffer import Outbox
from agent.runner import BACKOFF_MAX_S, AgentRunner
from agent.sender import SendError


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeCollector:
    def __init__(self):
        self.n = 0
        self.resets = 0

    def collect(self):
        self.n += 1
        return {"computer_id": "PC01", "n": self.n, "timestamp": f"t{self.n}"}

    def reset_baseline(self):
        self.resets += 1


class FakeSession:
    idle_threshold_s = 300.0

    def read(self):
        return {"session_status": "logged_in", "usage_status": "active", "idle_seconds": 3.0}


class FakeSender:
    def __init__(self):
        self.samples, self.events, self.heartbeats = [], [], []
        self.fail = None  # SendError to raise
        self.bad = set()  # sample numbers the server rejects with 422

    def _check(self):
        if self.fail:
            raise self.fail

    def send_samples(self, samples):
        self._check()
        if any(s["n"] in self.bad for s in samples):
            raise SendError("422", retry=False, status=422)
        self.samples += samples
        return len(samples)

    def status_event(self, body, timeout=None):
        self._check()
        self.events.append(body["event_type"])

    def heartbeat(self, body):
        self._check()
        self.heartbeats.append(body)
        return {"ok": True, "config": {"idle_threshold_s": 120}}


def make(config, tmp_path):
    clock = Clock()
    r = AgentRunner(config, collector=FakeCollector(), outbox=Outbox(tmp_path / "o.sqlite3"),
                    sender=FakeSender(), session=FakeSession(), clock=clock)
    return r, clock


def run_for(r, clock, seconds):
    end = clock.t + seconds
    while clock.t < end:
        wait = r.tick()
        clock.t += max(wait, 0.001)


def test_normal_schedule(config, tmp_path):
    r, clock = make(config, tmp_path)
    run_for(r, clock, 60)
    # 5 s samples for 60 s, all delivered except the last few still waiting for the 15 s flush.
    assert 10 <= len(r.sender.samples) <= 12
    assert [s["n"] for s in r.sender.samples] == list(range(1, len(r.sender.samples) + 1))
    assert len(r.sender.heartbeats) == 2
    hb = r.sender.heartbeats[0]
    assert hb["session_status"] == "logged_in" and hb["power_state"] == "awake" and hb["agent_version"]
    assert r.session.idle_threshold_s == 120  # taken from the server


def test_outage_buffers_then_backs_off_then_delivers_in_order(config, tmp_path):
    r, clock = make(config, tmp_path)
    r.sender.fail = SendError("down", retry=True)
    run_for(r, clock, 120)
    assert r.sender.samples == [] and r.outbox.count("telemetry") >= 23
    assert r._backoff > config.send_interval_s  # backing off, not hammering
    r.sender.fail = None
    run_for(r, clock, BACKOFF_MAX_S + 30)
    assert r.outbox.count() <= 3
    ns = [s["n"] for s in r.sender.samples]
    assert ns == sorted(ns) and ns[0] == 1  # nothing lost, original order


def test_rejected_key_keeps_data_and_waits_long(config, tmp_path):
    r, clock = make(config, tmp_path)
    r.sender.fail = SendError("401", retry=False, auth=True, status=401)
    run_for(r, clock, 20)
    assert r._backoff == BACKOFF_MAX_S
    assert r.outbox.count("telemetry") > 0


def test_invalid_sample_dropped_alone(config, tmp_path):
    r, clock = make(config, tmp_path)
    r.sender.bad = {2}
    run_for(r, clock, 31)
    ns = [s["n"] for s in r.sender.samples]
    assert 2 not in ns and 1 in ns and 3 in ns


def test_events_go_first_and_sleep_is_sent_immediately(config, tmp_path):
    r, clock = make(config, tmp_path)
    run_for(r, clock, 6)
    r.handle_event("lock")
    assert r.next_heartbeat <= clock.t  # reports the new state at the next tick
    r.handle_event("sleep")
    assert r.sender.events == ["lock", "sleep"]  # flushed straight away, in order
    assert r.outbox.count("status") == 0


def test_sleep_event_kept_when_network_already_gone(config, tmp_path):
    r, clock = make(config, tmp_path)
    r.sender.fail = SendError("down", retry=True)
    r.handle_event("sleep")
    assert r.outbox.count("status") == 1
    r.sender.fail = None
    r.handle_event("wake")
    assert r.collector.resets == 1
    run_for(r, clock, 1)
    assert r.sender.events == ["sleep", "wake"]


def test_long_gap_resets_baseline(config, tmp_path):
    r, clock = make(config, tmp_path)
    run_for(r, clock, 6)
    clock.t += 3600  # e.g. sleep in console mode, without a wake event
    before = r.collector.n
    r.tick()
    assert r.collector.resets == 1 and r.collector.n == before  # no sample spanning the gap


def test_stop_sends_agent_stop(config, tmp_path):
    r, _ = make(config, tmp_path)
    r.stop("shutdown")
    assert r.sender.events == ["shutdown"] and r.stop_event.is_set()


def test_unknown_event_ignored(config, tmp_path):
    r, _ = make(config, tmp_path)
    r.handle_event("hibernate-ish")
    assert r.outbox.count() == 0
