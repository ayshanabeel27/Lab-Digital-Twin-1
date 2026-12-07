from collections import namedtuple

from agent.collector import Collector

Disk = namedtuple("Disk", "read_bytes write_bytes")
Net = namedtuple("Net", "bytes_sent bytes_recv")
Mem = namedtuple("Mem", "percent used available")
Usage = namedtuple("Usage", "percent")
MB = 1024 * 1024


class FakePs:
    def __init__(self):
        self.disk = Disk(0, 0)
        self.net = Net(0, 0)
        self.cpu_calls = 0

    def cpu_percent(self, interval=None, percpu=False):
        assert interval is None  # never blocks
        self.cpu_calls += 1
        return [10.0, 30.0] if percpu else 20.0

    def disk_io_counters(self):
        return self.disk

    def net_io_counters(self):
        return self.net

    def virtual_memory(self):
        return Mem(50.0, 4 * 1024**3, 4 * 1024**3)

    def disk_usage(self, path):
        return Usage(61.234)

    def boot_time(self):
        return 1_700_000_000.0

    def pids(self):
        return list(range(123))


class NoSensors:
    def read(self):
        return None, None


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def make(config):
    ps, clock = FakePs(), Clock()
    return Collector(config, sensors=NoSensors(), clock=clock, ps=ps), ps, clock


def test_rates_are_deltas_over_elapsed_time(config):
    c, ps, clock = make(config)
    ps.disk = Disk(10 * MB, 5 * MB)
    ps.net = Net(2 * MB, 8 * MB)
    clock.t += 5
    s = c.collect()
    assert s["disk_read_rate"] == 2.0 and s["disk_write_rate"] == 1.0
    assert s["net_sent_rate"] == 0.4 and s["net_recv_rate"] == 1.6
    assert s["cpu_pct"] == 20.0 and s["cpu_per_core"] == [10.0, 30.0]
    assert s["disk_pct"] == 61.23 and s["process_count"] == 123
    assert s["computer_id"] == "PC01" and s["timestamp"].endswith("+00:00")


def test_counter_reset_gives_null_not_negative(config):
    c, ps, clock = make(config)
    ps.disk = Disk(10 * MB, 10 * MB)
    clock.t += 5
    c.collect()
    ps.disk = Disk(1 * MB, 20 * MB)  # read counter went backwards
    clock.t += 5
    s = c.collect()
    assert s["disk_read_rate"] is None
    assert s["disk_write_rate"] == 2.0


def test_missing_hardware_sensors_are_null(config):
    c, _, clock = make(config)
    clock.t += 5
    s = c.collect()
    assert s["cpu_temperature"] is None and s["fan_rpm"] is None


def test_no_personal_data_fields(config):
    c, _, clock = make(config)
    clock.t += 5
    keys = set(c.collect())
    assert keys == {
        "computer_id", "room_id", "timestamp", "cpu_pct", "cpu_per_core", "ram_pct", "ram_used_gb",
        "ram_available_gb", "disk_pct", "disk_read_rate", "disk_write_rate", "net_sent_rate", "net_recv_rate",
        "process_count", "cpu_temperature", "fan_rpm", "uptime_s", "boot_time",
    }


def test_real_psutil_sample_shape(config):
    """One sample from the real psutil on this machine."""
    c = Collector(config, sensors=NoSensors())
    s = c.collect()
    assert 0 <= s["cpu_pct"] <= 100 and 0 <= s["ram_pct"] <= 100
    assert s["process_count"] > 0
