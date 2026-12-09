"""Collector configuration, a JSON file (default /etc/labtwin-collector/config.json,
or LABTWIN_COLLECTOR_CONFIG, or --config). See config.example.json."""
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path("/etc/labtwin-collector/config.json")


class ConfigError(ValueError):
    pass


@dataclass
class DhtConfig:
    enabled: bool = True
    sensor_id: str = "DHT22_01"
    backend: str = "iio"  # "iio" (kernel driver) or "adafruit"
    gpio_pin: int | None = None  # BCM number; must match dtoverlay=dht11,gpiopin=N for "iio"
    iio_device: str | None = None  # auto-detected when null
    interval_s: float = 30.0


@dataclass
class MeterConfig:
    meter_id: str
    port: str  # /dev/serial0 (Pi UART, GPIO14/15) or a USB adapter such as /dev/ttyUSB0
    address: int = 1  # Modbus address; each meter on a shared bus needs its own
    interval_s: float = 10.0
    enabled: bool = True


@dataclass
class CollectorConfig:
    server_url: str
    api_key: str
    data_dir: Path = Path("/var/lib/labtwin-collector")
    log_dir: Path | None = None
    request_timeout_s: float = 10.0
    ca_bundle: str | None = None
    require_time_sync: bool = True  # the Pi has no battery clock: wait for NTP before timestamping
    max_buffered: int = 200000
    dht: DhtConfig = field(default_factory=DhtConfig)
    meters: list[MeterConfig] = field(default_factory=list)

    @property
    def api_base(self):
        return self.server_url.rstrip("/") + "/api"

    @property
    def buffer_path(self):
        return self.data_dir / "buffer.sqlite3"


def _build(cls, raw, where):
    known = set(cls.__dataclass_fields__)
    unknown = set(raw) - known - {"_comment"}
    if unknown:
        raise ConfigError(f"Unknown keys in {where}: {', '.join(sorted(unknown))}")
    try:
        return cls(**{k: v for k, v in raw.items() if k in known})
    except TypeError as e:
        raise ConfigError(f"{where}: {e}") from None


def load_config(path=None) -> CollectorConfig:
    path = Path(path or os.environ.get("LABTWIN_COLLECTOR_CONFIG") or DEFAULT_PATH)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"Config file not found: {path}") from None
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path} is not valid JSON: {e}") from None

    raw = dict(raw)
    dht = _build(DhtConfig, raw.pop("dht", {}), "dht")
    meters = [_build(MeterConfig, m, f"meters[{i}]") for i, m in enumerate(raw.pop("meters", []))]
    cfg = _build(CollectorConfig, raw, "config")
    cfg.dht, cfg.meters = dht, meters
    cfg.data_dir = Path(cfg.data_dir)
    cfg.log_dir = Path(cfg.log_dir) if cfg.log_dir else cfg.data_dir / "logs"

    if not cfg.api_key or cfg.api_key.startswith("PASTE"):
        raise ConfigError("api_key is missing or still the placeholder; run 'flask create-sensor-key' on the server")
    if not cfg.server_url.startswith(("http://", "https://")):
        raise ConfigError("server_url must start with http:// or https://")
    if dht.backend not in ("iio", "adafruit"):
        raise ConfigError("dht.backend must be 'iio' or 'adafruit'")
    if dht.enabled and dht.backend == "adafruit" and dht.gpio_pin is None:
        raise ConfigError("dht.gpio_pin is required for the adafruit backend")
    if dht.interval_s < 2:
        raise ConfigError("dht.interval_s must be at least 2 (DHT22 limit)")
    seen = set()
    for m in meters:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", m.meter_id):
            raise ConfigError(f"bad meter_id {m.meter_id!r}")
        if not 1 <= m.address <= 248:
            raise ConfigError(f"{m.meter_id}: address must be 1-247, or 248 (0xF8, any single meter)")
        if m.interval_s < 1:
            raise ConfigError(f"{m.meter_id}: interval_s must be at least 1")
        if m.address == 248 and sum(1 for o in meters if o.enabled and o.port == m.port) > 1:
            raise ConfigError(f"{m.meter_id}: address 248 only works with one meter on {m.port}")
        key = (m.port, m.address)
        if m.enabled and key in seen:
            raise ConfigError(f"two meters share port {m.port} and address {m.address}; give each its own address")
        seen.add(key)
    return cfg
