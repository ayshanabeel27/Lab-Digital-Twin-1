"""Minimal Modbus RTU framing for the PZEM-004T v3.0 (function 0x04 and 0x06).

Frame: address, function, data..., CRC16 (polynomial 0xA001, initial 0xFFFF),
CRC sent low byte first, as in standard Modbus RTU.
"""
import struct


GENERAL_ADDRESS = 0xF8  # PZEM "general address": any single meter answers it


class ModbusError(Exception):
    """A reply that is missing, corrupted or an exception response."""


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def with_crc(frame: bytes) -> bytes:
    return frame + struct.pack("<H", crc16(frame))


def read_input_registers_request(address: int, start: int, count: int) -> bytes:
    return with_crc(struct.pack(">BBHH", address, 0x04, start, count))


def write_single_register_request(address: int, register: int, value: int) -> bytes:
    return with_crc(struct.pack(">BBHH", address, 0x06, register, value))


def check_frame(frame: bytes, address: int, function: int) -> bytes:
    """Validate CRC, address and function; returns the payload after the function byte."""
    if len(frame) < 5:
        raise ModbusError(f"short reply ({len(frame)} bytes)")
    if crc16(frame[:-2]) != struct.unpack("<H", frame[-2:])[0]:
        raise ModbusError("CRC mismatch")
    if address != GENERAL_ADDRESS and frame[0] != address:
        raise ModbusError(f"reply from address {frame[0]}, expected {address}")
    if frame[1] == function | 0x80:
        raise ModbusError(f"device returned exception code {frame[2]}")
    if frame[1] != function:
        raise ModbusError(f"unexpected function {frame[1]:#x}")
    return frame[2:-2]


def parse_input_registers(frame: bytes, address: int, count: int) -> list[int]:
    payload = check_frame(frame, address, 0x04)
    if payload[0] != count * 2 or len(payload) != 1 + count * 2:
        raise ModbusError("wrong register count in reply")
    return list(struct.unpack(f">{count}H", payload[1:]))
