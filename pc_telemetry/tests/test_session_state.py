import json

from agent.session_state import SessionMonitor, classify_usage, read_helper_idle


def test_classify_usage():
    assert classify_usage(None, 300) == "unknown"
    assert classify_usage(299.9, 300) == "active"
    assert classify_usage(300, 300) == "idle"


def test_helper_file_fresh_stale_missing(tmp_path):
    assert read_helper_idle(tmp_path, 2) is None
    (tmp_path / "session_2.json").write_text(json.dumps({"idle_seconds": 40, "written_at": 1000.0}))
    assert read_helper_idle(tmp_path, 2, now=1005.0) == 45.0  # aged by the file's age
    assert read_helper_idle(tmp_path, 2, now=1030.0) is None  # helper stopped: don't trust it
    (tmp_path / "session_2.json").write_text("garbage")
    assert read_helper_idle(tmp_path, 2, now=1001.0) is None


def test_non_windows_reports_unknown(tmp_path):
    assert SessionMonitor(tmp_path, in_service=True).read() == {
        "session_status": "unknown", "usage_status": "unknown", "idle_seconds": None}
