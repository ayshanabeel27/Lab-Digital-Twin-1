# Raspberry Pi sensor collectors

Reads the lab's DHT22 (room temperature and humidity) and the two PZEM-004T
v3.0 energy meters on the Raspberry Pi 4, and posts the readings to the Flask
API (`POST /api/environment`, `POST /api/energy`). It runs as the systemd
service `labtwin-collector`.

- Every reading carries `data_quality_status`: `ok`, `read_failed` (DHT22 gave
  no valid data after 3 tries), `no_response` / `bad_reply` (meter silent or
  corrupt reply), or `out_of_range` (that value was outside the sensor's range
  and is sent as null). Failed sensors are still reported, with null values, so
  the dashboard can tell "sensor down" from "no data". Nothing is estimated.
- Readings wait in a SQLite outbox (`/var/lib/labtwin-collector/buffer.sqlite3`)
  until the API confirms them. When the API is down they are kept and sent in
  order later, with a 5 s to 300 s backoff.
- The Pi has no battery clock. After a power cut it boots with a stale time
  until NTP syncs, so the collector holds readings until `timedatectl` reports
  the clock synchronised (`require_time_sync`).
- The Pi's own CPU temperature is never read or sent.

| Sensor | Default interval | Sent to | Meter → PC |
|---|---|---|---|
| DHT22 `DHT22_01` | 30 s | `/api/environment` | room |
| PZEM-004T `METER01` | 10 s | `/api/energy` | PC01 (set in the backend's `energy_meters` table) |
| PZEM-004T `METER02` | 10 s | `/api/energy` | PC02 |

## Wiring (to confirm)

The GPIO pin and the serial ports are **not decided yet**; they are set in
`/etc/labtwin-collector/config.json`, not in code.

**DHT22** (3 pins used: VCC, DATA, GND)
- VCC to 3.3 V (pin 1), GND to any ground, DATA to a free GPIO, for example
  GPIO4 (physical pin 7).
- A 10 kΩ pull-up between DATA and 3.3 V, unless the module board already has
  one (most 3-pin breakout boards do).
- Enable the kernel driver for that pin, using the BCM number, in
  `/boot/firmware/config.txt`, then reboot:
  ```
  dtoverlay=dht11,gpiopin=4
  ```
  The kernel's `dht11` driver also reads the DHT22. Check with
  `cat /sys/bus/iio/devices/iio:device0/in_temp_input` (millidegrees C).
  Set the same number in `dht.gpio_pin` for reference.

**PZEM-004T v3.0** (Modbus RTU, 9600 baud 8N1, 5 V TTL)
- Easiest: one USB-to-TTL adapter per meter. Each appears as `/dev/ttyUSB0`,
  `/dev/ttyUSB1`. Use stable names from `/dev/serial/by-id/` in the config so
  they don't swap after a reboot.
- Or both meters on the Pi's UART (`/dev/serial0`, pins 8 TX / 10 RX) sharing
  one bus. Then each meter needs its own address (below). The PZEM's TX is
  5 V logic and the Pi's GPIO is 3.3 V: use a level shifter or a resistor
  divider on the PZEM TX → Pi RX line. Enable the UART with `raspi-config` →
  Interface Options → Serial Port (login shell: No, hardware: Yes).
- The meter's 5 V and GND must both be connected (they power its optocouplers).
- Older PZEM-004T v1/v2 modules use a different protocol and will report
  `no_response`. The board must say V3.0.
- **Mains voltage:** the meter's AC side carries 230 V. Have it wired by
  someone qualified, inside a closed enclosure, before touching the TTL side.

**Giving meters separate addresses** (only for a shared bus): connect one meter
alone and run

```bash
cd /opt/labtwin-collector && sudo -u labtwin venv/bin/python -m collector set-address --port /dev/serial0 --address 2
```

Then set `"address": 2` for that meter in the config.

## Install on the Pi

```bash
# on the Pi, with the backend already installed:
cd backend && flask --app wsgi create-sensor-key raspberry-pi     # copy the printed key
cd ../hardware && sudo ./install.sh
sudo nano /etc/labtwin-collector/config.json                      # key, DHT22 pin, meter ports
cd /opt/labtwin-collector && sudo -u labtwin venv/bin/python -m collector check --config /etc/labtwin-collector/config.json
sudo systemctl start labtwin-collector
journalctl -u labtwin-collector -f
```

`check` reads every sensor once, prints the values and sends nothing. It exits
with 1 if any sensor is not `ok`.

## Checks on the Pi

| Do this | Expect |
|---|---|
| `collector check` | DHT22 about room temperature; meters show ~230 V and 50 Hz |
| Breathe on the DHT22 | humidity rises within a minute on the dashboard |
| Switch PC01 on, then off | METER01 power rises, then falls to a few watts |
| Unplug a meter's adapter | that meter reports `no_response`; the other keeps working |
| `sudo systemctl stop` the backend for 2 min | readings arrive afterwards, with no gap |
| Reboot the Pi with no network | readings start only after the clock syncs |

## Development and tests

```bash
cd hardware
pip install pyserial pytest
python -m pytest -q
```

The tests use a software PZEM (`tests/fake_pzem.py`) that answers Modbus frames
like the meter's manual describes, and a fake `/sys/bus/iio` directory. They
have not been run against the real DHT22 or meters yet; that needs the checks
above on the Pi.

Layout: `collector/dht.py` (DHT22), `collector/pzem.py` + `modbus.py`
(meters), `collector/runner.py` (schedule, outbox, delivery),
`collector/config.py`, `config.example.json`, `systemd/`, `install.sh`.
