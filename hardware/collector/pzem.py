"""PZEM-004T v3.0 energy meter over a serial (TTL) link, Modbus RTU 9600 8N1.

Input registers 0x0000-0x0009 (Peacefair PZEM-004T V3.0 user manual):
  0 voltage 0.1 V | 1-2 current 0.001 A (low word first) | 3-4 power 0.1 W
  5-6 energy 1 Wh | 7 frequency 0.1 Hz | 8 power factor 0.01 | 9 alarm

The older PZEM-004T v1/v2 use a different, non-Modbus protocol and will not
answer here. The lab's board is marked PZEM-004T-100A (V4.0). Peacefair
sells it as the successor of V3.0, but its register map has not been checked
against a V4.0 manual yet: run `python -m collector probe` once and compare
the decoded voltage and frequency with the mains (about 230 V, 50 Hz). A meter that does not answer gives a reading with every value
null and data_quality_status "no_response"; nothing is estimated.
"""
import logging
import time

from .modbus import ModbusError, parse_input_registers, read_input_registers_request, \
    write_single_register_request, check_frame

log = logging.getLogger("labtwin.pzem")
REPLY_LEN = 25  # 3 header + 20 data + 2 CRC
FIELDS = ("voltage", "current", "active_power", "energy_kwh", "frequency", "power_factor")
# Measuring ranges of the 10 A / 100 A models; anything outside is a bad read.
LIMITS = {"voltage": (0, 300), "current": (0, 100), "active_power": (0, 25000), "energy_kwh": (0, 10000),
          "frequency": (40, 70), "power_factor": (0, 1)}


def decode(regs: list[int]) -> dict:
    def u32(lo, hi):
        return regs[lo] | (regs[hi] << 16)

    return {
        "voltage": round(regs[0] * 0.1, 1),
        "current": round(u32(1, 2) * 0.001, 3),
        "active_power": round(u32(3, 4) * 0.1, 1),
        "energy_kwh": round(u32(5, 6) / 1000.0, 3),
        "frequency": round(regs[7] * 0.1, 1),
        "power_factor": round(regs[8] * 0.01, 2),
    }


def validate(values: dict) -> tuple[dict, str]:
    """Null any value outside the meter's range; returns (values, quality)."""
    quality = "ok"
    out = dict(values)
    for k, (lo, hi) in LIMITS.items():
        v = out.get(k)
        if v is not None and not lo <= v <= hi:
            log.warning("%s=%s outside %s-%s; sent as null", k, v, lo, hi)
            out[k] = None
            quality = "out_of_range"
    return out, quality


def open_serial(port: str, timeout: float = 1.0):
    import serial  # pyserial

    return serial.Serial(port, baudrate=9600, bytesize=8, parity="N", stopbits=1, timeout=timeout)


class PzemMeter:
    def __init__(self, meter_id: str, port: str, address: int = 1, *, retries: int = 2, opener=open_serial):
        self.meter_id = meter_id
        self.port = port
        self.address = address
        self.retries = retries
        self._opener = opener
        self._ser = None

    def _serial(self):
        if self._ser is None:
            self._ser = self._opener(self.port)
        return self._ser

    def close(self):
        if self._ser is not None:
            try:
                self._ser.close()
            finally:
                self._ser = None

    def _transact(self, request: bytes, reply_len: int) -> bytes:
        ser = self._serial()
        ser.reset_input_buffer()
        ser.write(request)
        reply = ser.read(reply_len)
        if not reply:
            raise ModbusError("no reply")
        if len(reply) < reply_len and len(reply) >= 2 and reply[1] & 0x80:
            reply += ser.read(5 - len(reply))  # exception replies are 5 bytes
        return reply

    def read_registers(self) -> list[int]:
        last = None
        for attempt in range(self.retries + 1):
            try:
                reply = self._transact(read_input_registers_request(self.address, 0, 10), REPLY_LEN)
                return parse_input_registers(reply, self.address, 10)
            except ModbusError as e:
                last = e
            except OSError as e:  # adapter unplugged, permission denied...
                last = e
                self.close()
            time.sleep(0.1 * (attempt + 1))
        raise last

    def read(self) -> dict:
        """One reading: measured values plus data_quality_status."""
        try:
            values, quality = validate(decode(self.read_registers()))
        except (ModbusError, OSError) as e:
            log.warning("%s on %s (address %d): %s", self.meter_id, self.port, self.address, e)
            values = dict.fromkeys(FIELDS)
            quality = "no_response" if "no reply" in str(e) or isinstance(e, OSError) else "bad_reply"
        return {"meter_id": self.meter_id, **values, "data_quality_status": quality}

    def set_address(self, new_address: int, current_address: int = 0xF8):
        """Give a meter its own address (holding register 0x0002). Connect only that meter."""
        if not 1 <= new_address <= 0xF7:
            raise ValueError("address must be 1-247")
        req = write_single_register_request(current_address, 0x0002, new_address)
        reply = self._transact(req, 8)
        check_frame(reply, current_address, 0x06)
        self.address = new_address
