"""Request validation (pydantic). Unknown fields are ignored; missing sensor
values are allowed as null and are never replaced by guesses."""
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Pct = Optional[float]


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


def _aware(v: datetime) -> datetime:
    if v.tzinfo is None:
        raise ValueError("timestamp must include a UTC offset, e.g. 2026-12-07T09:00:00+00:00")
    return v.astimezone(timezone.utc)


class TelemetryIn(_Base):
    computer_id: str = Field(min_length=1, max_length=16)
    timestamp: datetime
    cpu_pct: Pct = Field(default=None, ge=0, le=100)
    cpu_per_core: Optional[list[float]] = Field(default=None, max_length=256)
    ram_pct: Pct = Field(default=None, ge=0, le=100)
    ram_used_gb: Optional[float] = Field(default=None, ge=0)
    ram_available_gb: Optional[float] = Field(default=None, ge=0)
    disk_pct: Pct = Field(default=None, ge=0, le=100)
    disk_read_rate: Optional[float] = Field(default=None, ge=0)
    disk_write_rate: Optional[float] = Field(default=None, ge=0)
    net_sent_rate: Optional[float] = Field(default=None, ge=0)
    net_recv_rate: Optional[float] = Field(default=None, ge=0)
    process_count: Optional[int] = Field(default=None, ge=0)
    cpu_temperature: Optional[float] = Field(default=None, ge=-20, le=150)
    fan_rpm: Optional[float] = Field(default=None, ge=0, le=30000)
    uptime_s: Optional[float] = Field(default=None, ge=0)

    _ts = field_validator("timestamp")(_aware)

    @field_validator("cpu_per_core")
    @classmethod
    def _cores(cls, v):
        if v is not None and any(x < 0 or x > 100 for x in v):
            raise ValueError("per-core values must be between 0 and 100")
        return v


class TelemetryBatchIn(_Base):
    samples: list[TelemetryIn] = Field(min_length=1)


SessionStatus = Literal["logged_in", "logged_out", "locked", "unlocked", "unknown"]
UsageStatus = Literal["active", "idle", "unknown"]
PowerState = Literal["awake", "sleep", "waking", "shutdown", "unknown"]


class HeartbeatIn(_Base):
    computer_id: str = Field(min_length=1, max_length=16)
    timestamp: datetime
    session_status: Optional[SessionStatus] = None
    usage_status: Optional[UsageStatus] = None
    power_state: Optional[PowerState] = "awake"
    idle_seconds: Optional[float] = Field(default=None, ge=0)
    agent_version: Optional[str] = Field(default=None, max_length=32)

    _ts = field_validator("timestamp")(_aware)


class StatusEventIn(_Base):
    """Explicit OS events: sleep, wake, shutdown, lock, unlock, logon, logoff, agent_start, agent_stop."""
    computer_id: str = Field(min_length=1, max_length=16)
    timestamp: datetime
    event_type: Literal[
        "sleep", "wake", "shutdown", "lock", "unlock", "logon", "logoff", "agent_start", "agent_stop"
    ]
    details: Optional[dict] = None

    _ts = field_validator("timestamp")(_aware)


class OccupancyIn(_Base):
    computer_id: str = Field(min_length=1, max_length=16)
    timestamp: datetime
    session_status: SessionStatus
    usage_status: Optional[UsageStatus] = None
    idle_seconds: Optional[float] = Field(default=None, ge=0)

    _ts = field_validator("timestamp")(_aware)


class EnvironmentIn(_Base):
    sensor_id: str = Field(min_length=1, max_length=32)
    timestamp: datetime
    ambient_temperature: Optional[float] = Field(default=None, ge=-40, le=80)  # DHT22 range
    humidity: Optional[float] = Field(default=None, ge=0, le=100)
    data_quality_status: Optional[str] = Field(default=None, max_length=64)

    _ts = field_validator("timestamp")(_aware)


class EnergyIn(_Base):
    meter_id: str = Field(min_length=1, max_length=32)
    timestamp: datetime
    voltage: Optional[float] = Field(default=None, ge=0, le=300)
    current: Optional[float] = Field(default=None, ge=0, le=100)
    active_power: Optional[float] = Field(default=None, ge=0, le=25000)
    energy_kwh: Optional[float] = Field(default=None, ge=0)
    frequency: Optional[float] = Field(default=None, ge=40, le=70)
    power_factor: Optional[float] = Field(default=None, ge=0, le=1)
    data_quality_status: Optional[str] = Field(default=None, max_length=64)

    _ts = field_validator("timestamp")(_aware)


class LoginIn(_Base):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ComputerCreate(_Base):
    computer_id: str = Field(pattern=r"^PC\d{2,3}$")
    room_id: str = Field(default="LAB01", min_length=1, max_length=32)
    computer_name: Optional[str] = Field(default=None, max_length=64)
    model: Optional[str] = Field(default=None, max_length=128)
    operating_system: Optional[str] = Field(default=None, max_length=128)
    hardware_details: Optional[dict] = None
    is_enabled: bool = True


class ComputerUpdate(_Base):
    room_id: Optional[str] = Field(default=None, min_length=1, max_length=32)
    computer_name: Optional[str] = Field(default=None, max_length=64)
    model: Optional[str] = Field(default=None, max_length=128)
    operating_system: Optional[str] = Field(default=None, max_length=128)
    hardware_details: Optional[dict] = None
    is_enabled: Optional[bool] = None
