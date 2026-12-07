import json

import pytest

from agent.config import ConfigError, load_config


def write(tmp_path, **kw):
    base = {"computer_id": "PC03", "room_id": "LAB01", "server_url": "http://10.0.0.5", "api_key": "ldt_abc"}
    base.update(kw)
    p = tmp_path / "config.json"
    p.write_text(json.dumps({k: v for k, v in base.items() if v is not None}))
    return p


def test_loads_valid_config(tmp_path):
    cfg = load_config(write(tmp_path, data_dir=str(tmp_path / "d"), sample_interval_s=10))
    assert cfg.computer_id == "PC03"
    assert cfg.api_base == "http://10.0.0.5/api"
    assert cfg.sample_interval_s == 10
    assert cfg.buffer_path == tmp_path / "d" / "buffer.sqlite3"


@pytest.mark.parametrize("kw, msg", [
    ({"api_key": "PASTE_KEY_FROM_flask_create-agent-key"}, "placeholder"),
    ({"api_key": None}, "missing"),
    ({"computer_id": "lab-pc-1"}, "PC01"),
    ({"server_url": "10.0.0.5"}, "http"),
    ({"sample_interval": 5}, "Unknown"),
    ({"send_interval_s": 0}, "at least 1"),
])
def test_rejects_bad_config(tmp_path, kw, msg):
    with pytest.raises(ConfigError, match=msg):
        load_config(write(tmp_path, **kw))


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.json")


def test_shipped_templates_are_placeholders():
    """The PC config templates in the repo must never contain a real key."""
    from pathlib import Path

    files = sorted((Path(__file__).parents[1] / "configs").glob("PC*.json"))
    assert [f.stem for f in files] == [f"PC{i:02d}" for i in range(1, 12)]
    for f in files:
        data = json.loads(f.read_text())
        assert data["computer_id"] == f.stem
        assert data["api_key"].startswith("PASTE")
