from collector.dht import Dht22, IioDht, SensorReadError, find_iio_device


def iio(tmp_path, temp="23400", hum="51200"):
    dev = tmp_path / "iio:device0"
    dev.mkdir()
    (dev / "name").write_text("dht11@4\n")
    if temp is not None:
        (dev / "in_temp_input").write_text(temp)
    (dev / "in_humidityrelative_input").write_text(hum)
    return dev


def test_iio_read_units(tmp_path):
    iio(tmp_path)
    assert find_iio_device(tmp_path).name == "iio:device0"
    r = Dht22("DHT22_01", IioDht(root=tmp_path), sleep=lambda s: None).read()
    assert r == {"sensor_id": "DHT22_01", "ambient_temperature": 23.4, "humidity": 51.2, "data_quality_status": "ok"}


def test_no_device_gives_read_failed(tmp_path):
    r = Dht22("DHT22_01", IioDht(root=tmp_path), sleep=lambda s: None).read()
    assert r["data_quality_status"] == "read_failed" and r["ambient_temperature"] is None


class Flaky:
    def __init__(self, fails):
        self.fails = fails

    def read_raw(self):
        if self.fails:
            self.fails -= 1
            raise SensorReadError("checksum")
        return 24.04, 48.96


def test_retries_at_least_two_seconds_apart():
    waits = []
    r = Dht22("d", Flaky(2), sleep=waits.append).read()
    assert r["data_quality_status"] == "ok" and r["ambient_temperature"] == 24.0
    assert waits == [2.0, 2.0]


def test_gives_up_after_attempts():
    r = Dht22("d", Flaky(5), sleep=lambda s: None).read()
    assert r["data_quality_status"] == "read_failed"


def test_out_of_range_nulled(tmp_path):
    iio(tmp_path, temp="95000")
    r = Dht22("d", IioDht(root=tmp_path), sleep=lambda s: None).read()
    assert r["ambient_temperature"] is None and r["humidity"] == 51.2 and r["data_quality_status"] == "out_of_range"
