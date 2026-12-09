"""DHT22 room temperature and humidity.

Two ways to read it, chosen in the config:

- "iio" (recommended): the kernel's dht11 driver, which also handles the
  DHT22. Enable it with  dtoverlay=dht11,gpiopin=<BCM pin>  in
  /boot/firmware/config.txt. Values appear in /sys/bus/iio/devices/iio:deviceN/
  as in_temp_input (milli-°C) and in_humidityrelative_input (milli-%RH).
- "adafruit": the adafruit-circuitpython-dht library on the given BCM pin.

The DHT22 often fails a single read (timing-sensitive one-wire protocol), so
each reading retries a few times, at least 2 s apart. If every try fails the
reading is sent with null values and data_quality_status "read_failed".
"""
import logging
import time
from pathlib import Path

log = logging.getLogger("labtwin.dht")
IIO_ROOT = Path("/sys/bus/iio/devices")
MIN_INTERVAL_S = 2.0
TEMP_RANGE = (-40.0, 80.0)  # DHT22 datasheet
HUM_RANGE = (0.0, 100.0)


class SensorReadError(Exception):
    pass


def find_iio_device(root: Path = IIO_ROOT) -> Path | None:
    for dev in sorted(root.glob("iio:device*")):
        try:
            if (dev / "name").read_text().strip().startswith("dht11"):
                return dev
        except OSError:
            continue
    return None


class IioDht:
    def __init__(self, device: str | None = None, root: Path = IIO_ROOT):
        self.device = Path(device) if device else None
        self.root = root

    def read_raw(self):
        dev = self.device or find_iio_device(self.root)
        if dev is None:
            raise SensorReadError("no dht11 IIO device; is dtoverlay=dht11,gpiopin=N set and the Pi rebooted?")
        try:
            temp = int((dev / "in_temp_input").read_text()) / 1000.0
            hum = int((dev / "in_humidityrelative_input").read_text()) / 1000.0
        except (OSError, ValueError) as e:  # the driver returns EIO / ETIMEDOUT on a failed read
            raise SensorReadError(str(e)) from None
        return temp, hum


class AdafruitDht:
    def __init__(self, gpio_pin: int):
        import adafruit_dht
        import board

        self._dev = adafruit_dht.DHT22(getattr(board, f"D{gpio_pin}"), use_pulseio=False)

    def read_raw(self):
        try:
            temp, hum = self._dev.temperature, self._dev.humidity
        except RuntimeError as e:
            raise SensorReadError(str(e)) from None
        if temp is None or hum is None:
            raise SensorReadError("no data")
        return float(temp), float(hum)


class Dht22:
    def __init__(self, sensor_id: str, backend, *, attempts: int = 3, sleep=time.sleep):
        self.sensor_id = sensor_id
        self.backend = backend
        self.attempts = attempts
        self.sleep = sleep

    def read(self) -> dict:
        last = None
        for i in range(self.attempts):
            if i:
                self.sleep(MIN_INTERVAL_S)
            try:
                temp, hum = self.backend.read_raw()
            except SensorReadError as e:
                last = e
                continue
            quality = "ok"
            if not TEMP_RANGE[0] <= temp <= TEMP_RANGE[1]:
                temp, quality = None, "out_of_range"
            if not HUM_RANGE[0] <= hum <= HUM_RANGE[1]:
                hum, quality = None, "out_of_range"
            if quality != "ok":
                log.warning("DHT22 value out of range; sent as null")
            return {"sensor_id": self.sensor_id, "ambient_temperature": None if temp is None else round(temp, 1),
                    "humidity": None if hum is None else round(hum, 1), "data_quality_status": quality}
        log.warning("DHT22 read failed %d times: %s", self.attempts, last)
        return {"sensor_id": self.sensor_id, "ambient_temperature": None, "humidity": None,
                "data_quality_status": "read_failed"}


def make_backend(cfg):
    if cfg.backend == "iio":
        return IioDht(cfg.iio_device)
    if cfg.backend == "adafruit":
        if cfg.gpio_pin is None:
            raise ValueError("dht.gpio_pin must be set for the adafruit backend")
        return AdafruitDht(cfg.gpio_pin)
    raise ValueError(f"unknown dht backend {cfg.backend!r}")
