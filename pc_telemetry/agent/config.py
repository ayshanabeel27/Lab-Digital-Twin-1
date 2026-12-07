"""Per-PC configuration, read from a JSON file.

Default location on Windows: C:\\ProgramData\\LabTwinAgent\\config.json
Override with the LABTWIN_AGENT_CONFIG environment variable or --config.
Each PC has its own file; no ID is hardcoded in the code.
"""
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "LabTwinAgent"
    return Path.home() / ".labtwin-agent"


def default_disk_path() -> str:
    if sys.platform == "win32":
        return os.environ.get("SystemDrive", "C:") + "\\"
    return "/"


class ConfigError(ValueError):
    pass


@dataclass
class AgentConfig:
    computer_id: str
    room_id: str
    server_url: str  # e.g. http://192.168.1.50  (Nginx on the Pi) — /api is appended
    api_key: str
    sample_interval_s: float = 5.0
    send_interval_s: float = 15.0
    heartbeat_interval_s: float = 30.0
    idle_threshold_s: float = 300.0  # replaced by the server's value after the first heartbeat
    disk_path: str = field(default_factory=default_disk_path)
    data_dir: Path = field(default_factory=default_data_dir)
    request_timeout_s: float = 10.0
    max_batch: int = 200
    max_buffered_samples: int = 60000  # about 3.5 days at one sample per 5 s
    ca_bundle: str | None = None  # custom CA file when the Pi uses a self-signed certificate
    read_hardware_sensors: bool = True  # CPU temperature / fan via LibreHardwareMonitor, if installed

    @property
    def api_base(self) -> str:
        return self.server_url.rstrip("/") + "/api"

    @property
    def buffer_path(self) -> Path:
        return self.data_dir / "buffer.sqlite3"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def idle_dir(self) -> Path:
        return self.data_dir / "idle"


def load_config(path: str | os.PathLike | None = None) -> AgentConfig:
    path = Path(path or os.environ.get("LABTWIN_AGENT_CONFIG") or default_data_dir() / "config.json")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"Config file not found: {path}") from None
    except json.JSONDecodeError as e:
        raise ConfigError(f"Config file {path} is not valid JSON: {e}") from None

    missing = [k for k in ("computer_id", "room_id", "server_url", "api_key") if not raw.get(k)]
    if missing:
        raise ConfigError(f"Config {path} is missing: {', '.join(missing)}")
    if not re.fullmatch(r"PC\d{2,3}", raw["computer_id"]):
        raise ConfigError("computer_id must look like PC01")
    if raw["api_key"].startswith("PASTE"):
        raise ConfigError("api_key is still the placeholder; run 'flask create-agent-key' on the server")
    if not raw["server_url"].startswith(("http://", "https://")):
        raise ConfigError("server_url must start with http:// or https://")

    known = set(AgentConfig.__dataclass_fields__)
    unknown = set(raw) - known - {"_comment"}
    if unknown:
        raise ConfigError(f"Unknown config keys: {', '.join(sorted(unknown))}")
    values = {k: v for k, v in raw.items() if k in known}
    if "data_dir" in values:
        values["data_dir"] = Path(values["data_dir"])
    cfg = AgentConfig(**values)
    for name in ("sample_interval_s", "send_interval_s", "heartbeat_interval_s"):
        if getattr(cfg, name) < 1:
            raise ConfigError(f"{name} must be at least 1 second")
    return cfg
