"""A software PZEM-004T v3.0 for tests: answers Modbus requests like the real meter."""
import struct

from collector.modbus import crc16, with_crc


def registers(voltage=230.1, current=1.0, power=180.5, energy_wh=12345, freq=50.0, pf=0.78, alarm=0):
    c, p = round(current * 1000), round(power * 10)
    return [round(voltage * 10), c & 0xFFFF, c >> 16, p & 0xFFFF, p >> 16, energy_wh & 0xFFFF, energy_wh >> 16,
            round(freq * 10), round(pf * 100), alarm]


class FakePzem:
    def __init__(self, address=1, regs=None):
        self.address = address
        self.regs = regs or registers()

    def respond(self, req: bytes) -> bytes:
        if len(req) != 8 or crc16(req[:-2]) != struct.unpack("<H", req[-2:])[0]:
            return b""
        addr, func, reg, val = struct.unpack(">BBHH", req[:6])
        if addr not in (self.address, 0xF8):
            return b""
        if func == 0x04:
            data = struct.pack(f">{val}H", *self.regs[reg:reg + val])
            return with_crc(bytes([addr, 0x04, len(data)]) + data)
        if func == 0x06 and reg == 0x0002:
            self.address = val
            return req  # echo
        return with_crc(bytes([addr, func | 0x80, 0x01]))


class FakeSerial:
    def __init__(self, device, corrupt=False):
        self.device, self.corrupt, self.out = device, corrupt, b""
        self.closed = False

    def reset_input_buffer(self):
        self.out = b""

    def write(self, data):
        self.out = self.device.respond(data) if self.device else b""
        if self.corrupt and self.out:
            self.out = self.out[:-1] + bytes([self.out[-1] ^ 0xFF])

    def read(self, n):
        chunk, self.out = self.out[:n], self.out[n:]
        return chunk

    def close(self):
        self.closed = True
