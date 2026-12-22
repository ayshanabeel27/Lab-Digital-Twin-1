# Raspberry Pi sensor collectors

Reads the lab's DHT22 (room temperature and humidity) and the PZEM-004T-100A
energy meter on the Raspberry Pi 4, and posts the readings to the Flask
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

| Sensor | Default interval | Sent to | Measures |
|---|---|---|---|
| DHT22 `DHT22_01` | 30 s | `/api/environment` | the room |
| PZEM-004T-100A `METER01` | 10 s | `/api/energy` | PC01 (set in the backend's `energy_meters` table) |

The lab has one meter, so `METER02` (registered by `flask seed`) simply has
no readings. A second meter can be added later in the config.

## Parts

| Part | Have it? | Notes |
|---|---|---|
| Raspberry Pi 4 Model B | yes | |
| Official 5.1 V 3 A USB-C supply (P3123) | yes | use this one; weaker chargers cause random faults |
| microSD card, 16 GB or more, with Raspberry Pi OS (64-bit) | ? | Raspberry Pi Imager; enable SSH while imaging |
| Ethernet cable to the lab network | ? | Wi-Fi also works |
| DHT22 on a 3-pin module (`+`, `out`, `-`) | yes | the module already has the pull-up resistor |
| PZEM-004T-100A **V4.0** with the solid-core current transformer (CT ring) | yes | board says `VCC=3.3-5.0V` |
| Female-to-female jumper wires | 7 needed | 3 for the DHT22 (the 3-wire cable that came with it is fine), 4 for the PZEM |
| 4-pin JST-XH cable for the PZEM's white connector | usually in the PZEM box | only if the jumper sockets don't grip the pins firmly |
| Mains parts for the meter (see below) | ? | an extension board or socket box for PC01, 1 mm² wire, an enclosure |
| Breadboard | not needed | everything plugs straight onto the Pi's pins |

## Wiring

Pi header pin numbers are the **physical** numbers (pin 1 is the corner pin
next to the SD-card end, marked with a square pad; odd pins are on the inner
row, even pins on the outer edge). Do all wiring with the Pi switched off.

```
                       Pi 4 GPIO header (top view, USB ports at the bottom)
   DHT22 +    ──────►  1  3.3V        5V  2
                       3  GPIO2       5V  4
                       5  GPIO3      GND  6  ◄── PZEM GND
   DHT22 out  ──────►  7  GPIO4  GPIO14  8  ◄── PZEM RX   (Pi TX)
   DHT22 -    ──────►  9  GND    GPIO15 10  ◄── PZEM TX   (Pi RX)
                      11  ...        ... 12
                      13  ...        ... 14
                      15  ...        ... 16
   PZEM VCC   ──────► 17  3.3V       ... 18
```

| From | To Pi pin | Wire |
|---|---|---|
| DHT22 `+` | 1 (3.3 V) | female-female |
| DHT22 `out` | 7 (GPIO4) | female-female |
| DHT22 `-` | 9 (GND) | female-female |
| PZEM `VCC` | 17 (3.3 V) | female-female |
| PZEM `GND` | 6 (GND) | female-female |
| PZEM `RX` | 8 (GPIO14, Pi TX) | female-female |
| PZEM `TX` | 10 (GPIO15, Pi RX) | female-female |

- TX and RX cross over: the meter's TX goes to the Pi's RX and the other way round.
- **Power the PZEM's TTL side from 3.3 V, not 5 V.** Its TX line is pulled up
  to whatever VCC is, and the Pi's pins are damaged by 5 V. The board is rated
  `VCC=3.3-5.0V`, so 3.3 V is within spec and needs no level shifter.
- The DHT22 also runs from 3.3 V. Keep its cable under about 1 m and keep the
  sensor away from the Pi and PC exhaust so it measures the room.

### Mains side of the meter (230 V: have a qualified electrician do this)

The PZEM measures the power of whatever runs through its CT ring, using the
mains voltage connected to its screw terminals. To measure PC01:

1. Use a dedicated extension board or socket box that only PC01 (and its
   monitor, if wanted) plugs into.
2. Inside a closed enclosure, connect the PZEM's voltage terminals to Live and
   Neutral of that supply, following the labels printed on the board and the
   diagram in the PZEM's box.
3. Pass **only the Live wire** of that supply through the CT ring (the ring is
   solid, so the wire has to be threaded through before it is terminated).
   Live and Neutral together through the ring cancel out and read 0 W.
4. Connect the CT's red and black leads to the CT terminals.
5. Close the enclosure before plugging in. The low-voltage TTL side is
   isolated from the mains by the board's optocouplers, but the screw
   terminals and the AC side of the board are live.

## Pi setup

1. Flash Raspberry Pi OS (64-bit, Bookworm) with Raspberry Pi Imager, boot,
   connect to the network, `sudo apt update && sudo apt full-upgrade`.
2. **Turn on the UART and turn off the serial login console** (otherwise the
   console talks over the meter's line):
   `sudo raspi-config` → Interface Options → Serial Port →
   "login shell over serial?" **No** → "serial port hardware enabled?" **Yes**.
3. Edit `/boot/firmware/config.txt` and add at the end:
   ```
   # DHT22 data on GPIO4 (pin 7), read by the kernel driver
   dtoverlay=dht11,gpiopin=4
   # Give GPIO14/15 the full PL011 UART (Bluetooth is not needed here)
   dtoverlay=disable-bt
   ```
   then `sudo systemctl disable hciuart` and `sudo reboot`.
   The kernel's `dht11` driver also reads the DHT22.
4. Check both are visible:
   ```bash
   ls -l /dev/serial0                                   # -> ttyAMA0
   cat /sys/bus/iio/devices/iio:device0/in_temp_input   # e.g. 24300 = 24.3 °C (may need 2-3 tries)
   ```

### About the V4.0 board

The meter is marked **PZEM-004T-100A (V4.0)**. The collector speaks the V3.0
Modbus RTU protocol (9600 8N1, input registers 0-9). Peacefair sells V4.0 as
the successor of V3.0, but its register map has not been checked against a
V4.0 manual. Before installing the service, run:

```bash
cd hardware && pip install pyserial==3.5
python3 -m collector probe --port /dev/serial0
```

It tries address 1 and the general address 0xF8 and prints the raw registers
and the decoded values. With the meter's AC side powered, voltage should read
about 230 V and frequency about 50 Hz. If it answers only at 0xF8, set
`"address": 248` in the config (fine for a single meter). If nothing answers,
or the values are clearly wrong, keep the output and the protocol sheet from
the PZEM's box: the decoding is one function in `collector/pzem.py`.

## Install on the Pi

```bash
# on the Pi, with the backend already installed:
cd backend && flask --app wsgi create-sensor-key raspberry-pi     # copy the printed key
cd ../hardware && sudo ./install.sh
sudo nano /etc/labtwin-collector/config.json                      # paste the key
cd /opt/labtwin-collector && sudo -u labtwin venv/bin/python -m collector check --config /etc/labtwin-collector/config.json
sudo systemctl start labtwin-collector
journalctl -u labtwin-collector -f
```

`check` reads every sensor once, prints the values and sends nothing. It exits
with 1 if any sensor is not `ok`.

## Checks on the Pi

| Do this | Expect |
|---|---|
| `collector check` | DHT22 about room temperature; the meter shows ~230 V and 50 Hz |
| Breathe on the DHT22 | humidity rises within a minute on the dashboard |
| Switch PC01 on, then off | METER01 power rises, then falls to a few watts |
| Pull the PZEM's TX wire | the meter reports `no_response`; the DHT22 keeps working |
| `sudo systemctl stop` the backend for 2 min | readings arrive afterwards, with no gap |
| Reboot the Pi with no network | readings start only after the clock syncs |

## Connect the meter to PC01 and measure the accuracy

The backend compares the meter's power with the power estimated from PC01's
CPU usage and shows MAE, RMSE, MAPE and accuracy on the dashboard's Energy
page. This measures how good the estimate is; it does not check the CPU, RAM
or temperature readings.

1. Have the electrician do the mains side (above). Only PC01's system unit
   should be on the metered socket: a monitor adds power that CPU usage cannot
   explain and lowers the accuracy.
2. With the Pi off, connect the four TTL wires (table above). If the DHT22
   already uses pin 17, the meter's `VCC` needs a 3.3 V splitter from the same
   pin. Never use pins 2 or 4 (5 V).
3. Turn the UART on (Pi setup, steps 2 and 3), then stop the collector so it
   does not hold the port, and run `probe`:
   ```bash
   sudo systemctl stop labtwin-collector
   cd /opt/labtwin-collector
   sudo -u labtwin venv/bin/python -m collector probe --port /dev/serial0
   ```
   Continue only if it shows about 230 V and 50 Hz.
4. In `/etc/labtwin-collector/config.json` set `"enabled": true` for `METER01`
   (and `"address": 248` if only 0xF8 answered), then
   `sudo systemctl start labtwin-collector`.
5. With PC01's monitoring agent running, do four workloads of 15 minutes each:
   idle, normal use (documents, browsing), medium load and high CPU load. Keep
   at least 30 minutes of data in total, with CPU usage varying by 20 points or more.
6. Open the Energy page and pick "3 hours".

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
