"""SQLAlchemy models. Every timestamp is stored as timestamptz in UTC.

Status dimensions (session, usage, power, connectivity, health) are kept in
separate columns on purpose: sleep, shutdown, unreachable and failure are
different things and must never be collapsed into one field.
"""
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from ..utils import utcnow

TS = DateTime(timezone=True)

SESSION_STATUSES = ("logged_in", "logged_out", "locked", "unlocked", "unknown")
USAGE_STATUSES = ("active", "idle", "unknown")
POWER_STATES = ("awake", "sleep", "waking", "shutdown", "unknown")
CONNECTIVITY = ("online", "unreachable", "unknown")
HEALTH_LEVELS = ("healthy", "warning", "critical", "unknown")
SEVERITIES = ("info", "warning", "critical")


def _in(col, values):
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{col} IS NULL OR {col} IN ({quoted})"


class Computer(db.Model):
    __tablename__ = "computers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    computer_id: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    room_id: Mapped[str] = mapped_column(String(32), nullable=False, default="LAB01")
    computer_name: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(128))
    operating_system: Mapped[str | None] = mapped_column(String(128))
    hardware_details: Mapped[dict | None] = mapped_column(JSONB)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)

    state = relationship("ComputerState", uselist=False, back_populates="computer")
    # The spec's computers.assigned_meter_id is read from energy_meters
    # (one source of truth, no circular foreign key).
    meters = relationship("EnergyMeter", back_populates="assigned_computer")


class ComputerState(db.Model):
    """Current state of each computer (one row per PC), updated on every heartbeat."""
    __tablename__ = "computer_state"
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), primary_key=True)
    session_status: Mapped[str | None] = mapped_column(String(16))
    usage_status: Mapped[str | None] = mapped_column(String(16))
    power_state: Mapped[str | None] = mapped_column(String(16))
    connectivity_status: Mapped[str] = mapped_column(String(16), nullable=False, default="unknown")
    last_heartbeat: Mapped[object | None] = mapped_column(TS)
    last_telemetry_at: Mapped[object | None] = mapped_column(TS)
    agent_version: Mapped[str | None] = mapped_column(String(32))
    updated_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)

    computer = relationship("Computer", back_populates="state")
    __table_args__ = (
        CheckConstraint(_in("session_status", SESSION_STATUSES), name="ck_state_session"),
        CheckConstraint(_in("usage_status", USAGE_STATUSES), name="ck_state_usage"),
        CheckConstraint(_in("power_state", POWER_STATES), name="ck_state_power"),
        CheckConstraint(_in("connectivity_status", CONNECTIVITY), name="ck_state_conn"),
    )


class TelemetrySample(db.Model):
    """Raw agent readings (every 5-10 s). Short-lived staging: rolled up into
    `telemetry` by the worker and deleted after RAW_TELEMETRY_RETENTION_H."""
    __tablename__ = "telemetry_samples"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)
    received_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    cpu_pct: Mapped[float | None] = mapped_column(Float)
    cpu_per_core: Mapped[list | None] = mapped_column(JSONB)
    ram_pct: Mapped[float | None] = mapped_column(Float)
    ram_used_gb: Mapped[float | None] = mapped_column(Float)
    ram_available_gb: Mapped[float | None] = mapped_column(Float)
    disk_pct: Mapped[float | None] = mapped_column(Float)
    disk_read_rate: Mapped[float | None] = mapped_column(Float)  # MB/s
    disk_write_rate: Mapped[float | None] = mapped_column(Float)  # MB/s
    net_sent_rate: Mapped[float | None] = mapped_column(Float)  # MB/s
    net_recv_rate: Mapped[float | None] = mapped_column(Float)  # MB/s
    process_count: Mapped[int | None] = mapped_column(Integer)
    cpu_temperature: Mapped[float | None] = mapped_column(Float)  # °C, null when unavailable
    fan_rpm: Mapped[float | None] = mapped_column(Float)
    uptime_s: Mapped[float | None] = mapped_column(Float)
    aggregated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint("computer_pk", "timestamp", name="uq_sample_pc_ts"),  # idempotent re-sends
        Index("ix_samples_pc_ts", "computer_pk", "timestamp"),
        Index("ix_samples_pending", "aggregated", "timestamp"),
    )


class Telemetry(db.Model):
    """Persisted telemetry: one aggregate row per computer per window (default 60 s)."""
    __tablename__ = "telemetry"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)  # window start
    window_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_pct: Mapped[float | None] = mapped_column(Float)  # mean over window
    cpu_pct_max: Mapped[float | None] = mapped_column(Float)
    cpu_per_core: Mapped[list | None] = mapped_column(JSONB)  # mean per core
    ram_pct: Mapped[float | None] = mapped_column(Float)
    ram_pct_max: Mapped[float | None] = mapped_column(Float)
    ram_used_gb: Mapped[float | None] = mapped_column(Float)
    ram_available_gb: Mapped[float | None] = mapped_column(Float)
    disk_pct: Mapped[float | None] = mapped_column(Float)
    disk_read_rate: Mapped[float | None] = mapped_column(Float)
    disk_write_rate: Mapped[float | None] = mapped_column(Float)
    disk_io_rate_max: Mapped[float | None] = mapped_column(Float)
    net_sent_rate: Mapped[float | None] = mapped_column(Float)
    net_recv_rate: Mapped[float | None] = mapped_column(Float)
    process_count: Mapped[float | None] = mapped_column(Float)
    cpu_temperature: Mapped[float | None] = mapped_column(Float)
    cpu_temperature_max: Mapped[float | None] = mapped_column(Float)
    fan_rpm: Mapped[float | None] = mapped_column(Float)
    fan_rpm_min: Mapped[float | None] = mapped_column(Float)
    data_quality_status: Mapped[str | None] = mapped_column(String(255))

    __table_args__ = (
        UniqueConstraint("computer_pk", "timestamp", "window_seconds", name="uq_telemetry_window"),
        Index("ix_telemetry_pc_ts", "computer_pk", "timestamp"),
    )


class ComputerStatusEvent(db.Model):
    """Every change of session / usage / power / connectivity state."""
    __tablename__ = "computer_status_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)
    session_status: Mapped[str | None] = mapped_column(String(16))
    usage_status: Mapped[str | None] = mapped_column(String(16))
    power_state: Mapped[str | None] = mapped_column(String(16))
    connectivity_status: Mapped[str | None] = mapped_column(String(16))
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)  # heartbeat_change, sleep, wake, shutdown, ...
    source: Mapped[str] = mapped_column(String(16), nullable=False)  # agent | watchdog
    event_details: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (Index("ix_status_events_pc_ts", "computer_pk", "timestamp"),)


class OccupancyStatus(db.Model):
    """Session/usage changes inferred from Windows (no occupancy sensors)."""
    __tablename__ = "occupancy_status"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)
    session_status: Mapped[str | None] = mapped_column(String(16))
    usage_status: Mapped[str | None] = mapped_column(String(16))
    idle_seconds: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="windows_agent")
    data_quality: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (Index("ix_occupancy_pc_ts", "computer_pk", "timestamp"),)


class EnvironmentalReading(db.Model):
    __tablename__ = "environmental_readings"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sensor_id: Mapped[str] = mapped_column(String(32), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)
    ambient_temperature: Mapped[float | None] = mapped_column(Float)  # °C
    humidity: Mapped[float | None] = mapped_column(Float)  # %RH
    data_quality_status: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        UniqueConstraint("sensor_id", "timestamp", name="uq_env_sensor_ts"),
        Index("ix_env_ts", "timestamp"),
    )


class EnergyMeter(db.Model):
    __tablename__ = "energy_meters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    meter_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    assigned_computer_pk: Mapped[int | None] = mapped_column(ForeignKey("computers.id", ondelete="SET NULL"))
    model: Mapped[str] = mapped_column(String(64), nullable=False, default="PZEM-004T 100A")
    hardware_revision: Mapped[str | None] = mapped_column(String(32))  # unknown until inspected
    communication_protocol: Mapped[str | None] = mapped_column(String(64))  # unverified until inspected
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    assigned_computer = relationship("Computer", back_populates="meters")


class EnergyReading(db.Model):
    __tablename__ = "energy_readings"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    meter_pk: Mapped[int] = mapped_column(ForeignKey("energy_meters.id", ondelete="CASCADE"), nullable=False)
    # The PC the meter was measuring at that time (meters can be moved for tests).
    computer_pk: Mapped[int | None] = mapped_column(ForeignKey("computers.id", ondelete="SET NULL"))
    timestamp: Mapped[object] = mapped_column(TS, nullable=False)
    voltage: Mapped[float | None] = mapped_column(Float)
    current: Mapped[float | None] = mapped_column(Float)
    active_power: Mapped[float | None] = mapped_column(Float)
    energy_kwh: Mapped[float | None] = mapped_column(Float)
    frequency: Mapped[float | None] = mapped_column(Float)
    power_factor: Mapped[float | None] = mapped_column(Float)
    data_quality_status: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        UniqueConstraint("meter_pk", "timestamp", name="uq_energy_meter_ts"),
        Index("ix_energy_pc_ts", "computer_pk", "timestamp"),
    )


class Prediction(db.Model):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(Float)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    prediction_type: Mapped[str] = mapped_column(String(32), nullable=False)  # e.g. prototype_risk
    prediction_horizon: Mapped[str | None] = mapped_column(String(32))
    features_used: Mapped[list | None] = mapped_column(JSONB)
    explanation: Mapped[dict | None] = mapped_column(JSONB)
    explanation_summary: Mapped[str | None] = mapped_column(Text)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    data_quality: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        CheckConstraint(_in("risk_level", HEALTH_LEVELS), name="ck_pred_level"),
        Index("ix_predictions_pc_ts", "computer_pk", "timestamp"),
    )


class Alert(db.Model):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    computer_pk: Mapped[int | None] = mapped_column(ForeignKey("computers.id", ondelete="CASCADE"))
    timestamp: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    alert_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict | None] = mapped_column(JSONB)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    acknowledged_at: Mapped[object | None] = mapped_column(TS)
    resolved_at: Mapped[object | None] = mapped_column(TS)

    computer = relationship("Computer")
    __table_args__ = (
        CheckConstraint(_in("severity", SEVERITIES), name="ck_alert_severity"),
        Index("ix_alerts_open", "computer_pk", "alert_type", "acknowledged"),
        Index("ix_alerts_ts", "timestamp"),
    )


class AdminUser(db.Model):
    __tablename__ = "admin_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="admin")
    created_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    last_login: Mapped[object | None] = mapped_column(TS)


class DeviceCredential(db.Model):
    """API keys for Windows agents (kind=agent, one per PC) and Raspberry Pi
    collectors (kind=sensor). Only a SHA-256 hash of each key is stored."""
    __tablename__ = "device_credentials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)  # computer_id or collector name
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    last_used_at: Mapped[object | None] = mapped_column(TS)
    revoked_at: Mapped[object | None] = mapped_column(TS)

    __table_args__ = (CheckConstraint("kind IN ('agent', 'sensor')", name="ck_cred_kind"),)


class ModelRegistry(db.Model):
    __tablename__ = "model_registry"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    training_date: Mapped[object | None] = mapped_column(TS)
    features: Mapped[list | None] = mapped_column(JSONB)
    evaluation_metrics: Mapped[dict | None] = mapped_column(JSONB)
    model_location: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="candidate")

    __table_args__ = (UniqueConstraint("model_name", "model_version", name="uq_model_version"),)


class SimulationRun(db.Model):
    """Simulation inputs and results. Never written to telemetry or predictions."""
    __tablename__ = "simulation_runs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    computer_pk: Mapped[int | None] = mapped_column(ForeignKey("computers.id", ondelete="SET NULL"))
    created_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    scenario_name: Mapped[str] = mapped_column(String(64), nullable=False)
    input_parameters: Mapped[dict] = mapped_column(JSONB, nullable=False)
    simulation_results: Mapped[dict | None] = mapped_column(JSONB)
    model_version: Mapped[str | None] = mapped_column(String(64))


class BackupHistory(db.Model):
    __tablename__ = "backup_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    backup_timestamp: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow)
    backup_location: Mapped[str] = mapped_column(String(512), nullable=False)
    backup_status: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    verification_status: Mapped[str | None] = mapped_column(String(32))
    triggered_by: Mapped[str] = mapped_column(String(16), nullable=False, default="schedule")
    details: Mapped[str | None] = mapped_column(Text)


class SystemSetting(db.Model):
    """Admin-configurable thresholds (key -> JSON value)."""
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict | list | float | int | str] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[object] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
