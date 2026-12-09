from datetime import datetime, timezone

from collector.config import CollectorConfig
from collector.outbox import Outbox
from collector.runner import BACKOFF_MAX_S, CollectorRunner, Source
from collector.sender import SendError


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


class Reader:
    def __init__(self, kind):
        self.kind, self.n = kind, 0

    def read(self):
        self.n += 1
        return {"meter_id": self.kind, "n": self.n, "data_quality_status": "ok"}


class FakeSender:
    def __init__(self):
        self.sent, self.fail, self.refuse = [], None, False

    def post(self, endpoint, body):
        if self.fail:
            raise self.fail
        if self.refuse:
            raise SendError("404", retry=False, status=404)
        self.sent.append((endpoint, body))
        return {"ok": True}


def make(tmp_path, sync=True):
    cfg = CollectorConfig(server_url="http://x", api_key="k", data_dir=tmp_path)
    clock = Clock()
    sources = [Source("DHT", "environment", Reader("dht"), 30), Source("M1", "energy", Reader("m1"), 10)]
    r = CollectorRunner(cfg, sources, Outbox(tmp_path / "o.db"), FakeSender(), clock=clock,
                        now=lambda: datetime(2026, 12, 7, tzinfo=timezone.utc), time_check=lambda: sync)
    return r, clock


def run_for(r, clock, seconds):
    end = clock.t + seconds
    while clock.t < end:
        clock.t += max(r.tick(), 0.01)


def test_each_sensor_on_its_interval(tmp_path):
    r, clock = make(tmp_path)
    run_for(r, clock, 60)
    eps = [e for e, _ in r.sender.sent]
    assert 2 <= eps.count("environment") <= 3 and 6 <= eps.count("energy") <= 7
    assert r.sender.sent[0][1]["timestamp"].endswith("+00:00")


def test_outage_keeps_readings_then_delivers(tmp_path):
    r, clock = make(tmp_path)
    r.sender.fail = SendError("down", retry=True)
    run_for(r, clock, 120)
    assert r.sender.sent == [] and r.outbox.count() >= 15
    r.sender.fail = None
    run_for(r, clock, BACKOFF_MAX_S)
    ns = [b["n"] for e, b in r.sender.sent if e == "energy"]
    assert ns == sorted(ns) and ns[0] == 1 and r.outbox.count() <= 2


def test_refused_reading_dropped_not_blocking(tmp_path):
    r, clock = make(tmp_path)
    r.sender.refuse = True
    run_for(r, clock, 15)
    assert r.outbox.count() == 0


def test_bad_key_backs_off_max(tmp_path):
    r, clock = make(tmp_path)
    r.sender.fail = SendError("401", retry=False, auth=True)
    run_for(r, clock, 15)
    assert r._backoff == BACKOFF_MAX_S and r.outbox.count() > 0


def test_holds_readings_until_clock_synced(tmp_path):
    r, clock = make(tmp_path, sync=False)
    run_for(r, clock, 60)
    assert r.outbox.count() == 0 and r.sender.sent == []
    r.time_check = lambda: True
    run_for(r, clock, 15)
    assert r.sender.sent
