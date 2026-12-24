# -*- coding: utf-8 -*-
"""Modbus-RTU 基础库：CRC16、组帧、收发、解析。

支持设备（寄存器见各厂家手册，地址从 0000H 开始）：
    temp_humi  温湿度         0000H 湿度x10  0001H 温度x10
    co2_th     CO2温湿度      0000H 湿度x10  0001H 温度x10  0002H CO2(1ppm)
    light_th   光照温湿度     0000H 湿度x10  0001H 温度x10  0002H 光照(1Lux)
    single_co2 单CO2          0000H CO2
    noise      噪声           0000H 噪声x10 (dB)
"""
import time

import serial

# ---------------- CRC16 (Modbus) ----------------
_TABLE = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ 0xA001 if _c & 1 else _c >> 1
    _TABLE.append(_c)


def crc16(data: bytes) -> int:
    """返回 16 位 CRC，低字节先发。"""
    crc = 0xFFFF
    for b in data:
        crc = (crc >> 8) ^ _TABLE[(crc ^ b) & 0xFF]
    return crc


def add_crc(frame_without_crc: bytes) -> bytes:
    c = crc16(frame_without_crc)
    return frame_without_crc + bytes([c & 0xFF, (c >> 8) & 0xFF])


def check_crc(frame: bytes) -> bool:
    if len(frame) < 3:
        return False
    return crc16(frame[:-2]) == (frame[-2] | (frame[-1] << 8))


def build_read(addr: int, start: int, count: int) -> bytes:
    """功能码 0x03 读保持寄存器。"""
    return add_crc(bytes([addr, 0x03, start >> 8, start & 0xFF, count >> 8, count & 0xFF]))


def build_write(addr: int, reg: int, value: int) -> bytes:
    """功能码 0x06 写单个寄存器（改地址/波特率用）。"""
    return add_crc(bytes([addr, 0x06, reg >> 8, reg & 0xFF, value >> 8, value & 0xFF]))


# ---------------- 设备定义 ----------------
# (字段名, 寄存器偏移, 有符号?, 倍率)
DEVICE_TYPES = {
    "temp_humi":  {"count": 2, "fields": [("humidity", 0, False, 0.1),
                                          ("temperature", 1, True, 0.1)]},
    "co2_th":     {"count": 3, "fields": [("humidity", 0, False, 0.1),
                                          ("temperature", 1, True, 0.1),
                                          ("co2", 2, False, 1.0)]},
    "light_th":   {"count": 3, "fields": [("humidity", 0, False, 0.1),
                                          ("temperature", 1, True, 0.1),
                                          ("lux", 2, False, 1.0)]},
    "single_co2": {"count": 1, "fields": [("co2", 0, False, 1.0)]},
    "noise":      {"count": 1, "fields": [("noise_db", 0, False, 0.1)]},
}


class ModbusError(Exception):
    pass


def parse_response(data: bytes, count: int) -> list:
    """校验并拆出 raw 寄存器值列表（每项 2 字节，大端）。"""
    if len(data) < 5:
        raise ModbusError(f"应答太短: {data.hex(' ')}")
    if not check_crc(data):
        raise ModbusError(f"CRC 校验失败: {data.hex(' ')}")

    addr, func = data[0], data[1]
    if func & 0x80:
        codes = {1: "非法功能码", 2: "非法数据地址", 3: "非法数据值", 4: "从站故障"}
        raise ModbusError(f"设备异常应答 {data.hex(' ')} -> {codes.get(data[2], '未知')}")

    n = data[2]
    payload = data[3:3 + n]
    if len(payload) != n or n != count * 2:
        raise ModbusError(f"字节数不符，期望 {count * 2} 实收 {n}: {data.hex(' ')}")

    return [ (payload[i] << 8) | payload[i + 1] for i in range(0, n, 2) ]


def decode(values: list, dev_type: str) -> dict:
    """把 raw 寄存器值转成带单位的物理量。"""
    spec = DEVICE_TYPES[dev_type]
    out = {}
    for name, idx, signed, scale in spec["fields"]:
        raw = values[idx]
        if signed and raw >= 0x8000:
            raw -= 0x10000
        v = raw * scale
        out[name] = int(v) if scale == 1.0 else round(v, 1)
    return out


# ---------------- 串口收发 ----------------
def open_port(port: str, baud: int = 4800, timeout: float = 0.5, **kw) -> serial.Serial:
    return serial.Serial(port=port, baudrate=baud, bytesize=kw.get("databits", 8),
                         parity=kw.get("parity", "N"), stopbits=kw.get("stopbits", 1),
                         timeout=timeout)


def transact(ser: serial.Serial, frame: bytes, expect: int, wait: float = 0.05) -> bytes:
    """发一帧、收一帧。返回实际收到的字节（长度可能不足）。"""
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    ser.write(frame)
    ser.flush()
    time.sleep(wait)

    buf = b""
    deadline = time.time() + (ser.timeout or 0.5) + 0.15
    while len(buf) < expect and time.time() < deadline:
        chunk = ser.read(expect - len(buf))
        if chunk:
            buf += chunk
    return buf


def read_device(ser: serial.Serial, addr: int, dev_type: str) -> dict:
    """读一台设备，返回 {字段: 值}。"""
    count = DEVICE_TYPES[dev_type]["count"]
    frame = build_read(addr, 0x0000, count)
    expect = 3 + count * 2 + 2
    resp = transact(ser, frame, expect)
    if not resp:
        raise ModbusError(f"无应答（地址 0x{addr:02X}）——检查接线/地址/波特率")
    values = parse_response(resp, count)
    return decode(values, dev_type)


# ---------------- 模拟（没接硬件时自测用） ----------------
class FakeSerial:
    """假装是个串口，用来在没有硬件时验证脚本逻辑。"""

    def __init__(self):
        self.timeout = 0.5
        self._pending = b""

    def reset_input_buffer(self):
        self._pending = b""

    def reset_output_buffer(self):
        pass

    def write(self, frame: bytes):
        if not check_crc(frame):
            return
        addr, func, hi, lo, ch, cl = frame[0], frame[1], frame[2], frame[3], frame[4], frame[5]
        n = (ch << 8) | cl
        payload = bytearray()
        for i in range(n):
            payload += bytes([0x01, 0x4D])       # 湿度 33.3 / 温度 21.2 之类
        body = bytes([addr, func, n * 2]) + bytes(payload)
        self._pending = add_crc(body)

    def flush(self):
        pass

    def read(self, size: int) -> bytes:
        out, self._pending = self._pending[:size], self._pending[size:]
        return out
