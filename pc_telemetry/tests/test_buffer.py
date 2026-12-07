from agent.buffer import Outbox


def test_fifo_and_delete(tmp_path):
    ob = Outbox(tmp_path / "b.sqlite3")
    for i in range(5):
        ob.put("telemetry", {"n": i})
    items = ob.peek("telemetry", 3)
    assert [p["n"] for _, p in items] == [0, 1, 2]
    ob.delete([i for i, _ in items])
    assert ob.count("telemetry") == 2


def test_survives_restart(tmp_path):
    ob = Outbox(tmp_path / "b.sqlite3")
    ob.put("status", {"event_type": "sleep"})
    ob.close()
    ob2 = Outbox(tmp_path / "b.sqlite3")
    assert ob2.peek("status", 10)[0][1] == {"event_type": "sleep"}


def test_limit_drops_oldest_telemetry_but_keeps_status(tmp_path):
    ob = Outbox(tmp_path / "b.sqlite3", max_samples=3)
    ob.put("status", {"event_type": "shutdown"})
    for i in range(6):
        ob.put("telemetry", {"n": i})
    assert [p["n"] for _, p in ob.peek("telemetry", 10)] == [3, 4, 5]
    assert ob.count("status") == 1
