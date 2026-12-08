import json
from pathlib import Path

import pytest

from collector.config import ConfigError, load_config

EXAMPLE = Path(__file__).parents[1] / "config.example.json"


def write(tmp_path, **changes):
    raw = json.loads(EXAMPLE.read_text())
    raw["api_key"] = "ldt_x"
    for k, v in changes.items():
        raw[k] = v
    p = tmp_path / "c.json"
    p.write_text(json.dumps(raw))
    return p


def test_example_is_valid_once_key_set(tmp_path):
    cfg = load_config(write(tmp_path, data_dir=str(tmp_path)))
    assert cfg.dht.backend == "iio" and cfg.dht.gpio_pin == 4
    assert [(m.meter_id, m.port) for m in cfg.meters] == [("METER01", "/dev/serial0")]
    assert cfg.api_base == "http://127.0.0.1:5000/api"


def test_example_placeholder_rejected():
    with pytest.raises(ConfigError, match="placeholder"):
        load_config(EXAMPLE)


def test_shared_bus_needs_distinct_addresses(tmp_path):
    meters = [{"meter_id": "METER01", "port": "/dev/serial0", "address": 1},
              {"meter_id": "METER02", "port": "/dev/serial0", "address": 1}]
    with pytest.raises(ConfigError, match="own address"):
        load_config(write(tmp_path, meters=meters))
    meters[1]["address"] = 2
    assert len(load_config(write(tmp_path, meters=meters)).meters) == 2
    meters[1]["address"] = 248
    with pytest.raises(ConfigError, match="only works with one meter"):
        load_config(write(tmp_path, meters=meters))


@pytest.mark.parametrize("changes, msg", [
    ({"dht": {"backend": "adafruit"}}, "gpio_pin"),
    ({"dht": {"interval_s": 1}}, "at least 2"),
    ({"dht": {"pin": 4}}, "Unknown"),
    ({"server_url": "pi.local"}, "http"),
])
def test_bad_config(tmp_path, changes, msg):
    with pytest.raises(ConfigError, match=msg):
        load_config(write(tmp_path, **changes))
