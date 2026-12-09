import pytest

from collector.modbus import ModbusError, crc16, read_input_registers_request
from collector.pzem import PzemMeter, decode, validate
from tests.fake_pzem import FakePzem, FakeSerial, registers


def test_read_request_matches_known_frame():
    # Widely published PZEM-004T v3.0 read-all request for address 1.
    assert read_input_registers_request(1, 0, 10) == bytes.fromhex("01040000000A700D")


def test_crc_of_frame_plus_crc_is_zero():
    frame = read_input_registers_request(7, 0, 10)
    assert crc16(frame) == 0


def test_decode_scaling_and_word_order():
    # Manual example: current registers 0x03E8, 0x0000 -> 1.000 A (low word first).
    v = decode(registers(voltage=230.1, current=1.0, power=4000.0, energy_wh=70000, freq=49.9, pf=0.95))
    assert v == {"voltage": 230.1, "current": 1.0, "active_power": 4000.0, "energy_kwh": 70.0,
                 "frequency": 49.9, "power_factor": 0.95}


def test_out_of_range_value_is_nulled():
    vals, q = validate({"voltage": 230, "current": 1, "active_power": 1, "energy_kwh": 1, "frequency": 99,
                        "power_factor": 1})
    assert vals["frequency"] is None and vals["voltage"] == 230 and q == "out_of_range"


def meter(device, **kw):
    return PzemMeter("METER01", "/dev/fake", device.address if device else 1,
                     opener=lambda port: FakeSerial(device, **kw), retries=1)


def test_meter_read_ok():
    r = meter(FakePzem()).read()
    assert r["data_quality_status"] == "ok" and r["voltage"] == 230.1 and r["active_power"] == 180.5
    assert r["energy_kwh"] == 12.345 and r["meter_id"] == "METER01"


def test_meter_not_answering_gives_nulls():
    r = meter(None).read()
    assert r["data_quality_status"] == "no_response"
    assert all(r[k] is None for k in ("voltage", "current", "active_power", "energy_kwh"))


def test_corrupted_reply_rejected():
    r = meter(FakePzem(), corrupt=True).read()
    assert r["data_quality_status"] == "bad_reply" and r["voltage"] is None


def test_other_address_does_not_answer():
    m = PzemMeter("METER02", "/dev/fake", 2, opener=lambda p: FakeSerial(FakePzem(address=1)), retries=0)
    assert m.read()["data_quality_status"] == "no_response"


def test_set_address():
    dev = FakePzem(address=1)
    m = PzemMeter("x", "/dev/fake", opener=lambda p: FakeSerial(dev))
    m.set_address(5)
    assert dev.address == 5 and m.read()["data_quality_status"] == "ok"
    with pytest.raises(ValueError):
        m.set_address(300)


def test_exception_reply():
    from collector.modbus import parse_input_registers, with_crc

    with pytest.raises(ModbusError, match="exception"):
        parse_input_registers(with_crc(bytes([1, 0x84, 2])), 1, 10)


def test_general_address_accepts_reply_from_meter_address():
    from collector.modbus import GENERAL_ADDRESS

    dev = FakePzem(address=1)

    class ReplyAs1(FakeSerial):
        def write(self, data):
            super().write(data)
            if self.out:  # meter answers with its own address 1
                from collector.modbus import with_crc
                self.out = with_crc(bytes([1]) + self.out[1:-2])

    m = PzemMeter("x", "/dev/fake", GENERAL_ADDRESS, opener=lambda p: ReplyAs1(dev))
    assert m.read()["data_quality_status"] == "ok"
