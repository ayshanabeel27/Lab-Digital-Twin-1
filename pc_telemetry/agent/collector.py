"""Telemetry collection.

Sampling strategy: psutil.cpu_percent(interval=None) returns usage since the
previous call, so calling it once per tick gives the average over the whole
5 s interval without blocking (the old code blocked 1 s and then read
per-core values over a few milliseconds). Disk and network counters are
cumulative since boot, so rates are computed from the difference between two
readings divided by the elapsed time, in MB/s. After sleep, or if a counter
goes backwards (reset/overflow), the rate is reported as null rather than a
wrong number.

Only performance counters are read. No keystrokes, screen content, window
titles, files or other user activity are collected.
"""
import logging
import platform
import time
from datetime import datetime, timezone

import psutil

from .sensors import HardwareSensors

log = logging.getLogger("labtwin.collector")
MB = 1024 * 1024


class Collector:
    def __init__(self, config, sensors: HardwareSensors | None = None, clock=time.monotonic, ps=psutil):
        self.config = config
        self.ps = ps
        self.clock = clock
        self.sensors = sensors or HardwareSensors(enabled=config.read_hardware_sensors)
        self._last = None  # (t, disk_counters, net_counters)
        self.reset_baseline()

    def reset_baseline(self):
        """Prime CPU and counter baselines (at start and after waking from sleep)."""
        self.ps.cpu_percent(interval=None)
        self.ps.cpu_percent(interval=None, percpu=True)
        self._last = (self.clock(), self._disk(), self._net())

    def _disk(self):
        try:
            return self.ps.disk_io_counters()
        except Exception:  # some systems have no disk counters
            return None

    def _net(self):
        try:
            return self.ps.net_io_counters()
        except Exception:
            return None

    @staticmethod
    def _rate(new, old, attr, dt):
        if new is None or old is None or dt <= 0:
            return None
        delta = getattr(new, attr) - getattr(old, attr)
        if delta < 0:
            return None
        return round(delta / MB / dt, 4)

    def collect(self) -> dict:
        now = self.clock()
        disk_io, net_io = self._disk(), self._net()
        last_t, last_disk, last_net = self._last
        dt = now - last_t
        self._last = (now, disk_io, net_io)

        mem = self.ps.virtual_memory()
        try:
            disk_pct = round(self.ps.disk_usage(self.config.disk_path).percent, 2)
        except OSError:
            log.warning("Cannot read disk usage for %s", self.config.disk_path)
            disk_pct = None
        boot = self.ps.boot_time()
        temp, fan = self.sensors.read()

        return {
            "computer_id": self.config.computer_id,
            "room_id": self.config.room_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cpu_pct": round(self.ps.cpu_percent(interval=None), 2),
            "cpu_per_core": [round(v, 2) for v in self.ps.cpu_percent(interval=None, percpu=True)],
            "ram_pct": round(mem.percent, 2),
            "ram_used_gb": round(mem.used / 1024**3, 3),
            "ram_available_gb": round(mem.available / 1024**3, 3),
            "disk_pct": disk_pct,
            "disk_read_rate": self._rate(disk_io, last_disk, "read_bytes", dt),
            "disk_write_rate": self._rate(disk_io, last_disk, "write_bytes", dt),
            "net_sent_rate": self._rate(net_io, last_net, "bytes_sent", dt),
            "net_recv_rate": self._rate(net_io, last_net, "bytes_recv", dt),
            "process_count": len(self.ps.pids()),
            "cpu_temperature": temp,
            "fan_rpm": fan,
            "uptime_s": round(time.time() - boot, 1),
            "boot_time": datetime.fromtimestamp(boot, timezone.utc).isoformat(),
        }


def system_info() -> dict:
    """Static OS/hardware details, sent once at start-up for the computers table."""
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_logical": psutil.cpu_count(logical=True),
        "cpu_physical": psutil.cpu_count(logical=False),
        "ram_total_gb": round(psutil.virtual_memory().total / 1024**3, 2),
        "hostname": platform.node(),
    }
