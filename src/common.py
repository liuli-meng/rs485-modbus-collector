# -*- coding: utf-8 -*-
"""四个传感器脚本共用的底层工具。"""
import csv
import os
import time
from datetime import datetime

import serial

from modbus485 import build_read, check_crc, parse_response

PORT = "COM3"
BAUD = 4800
ADDR = 1
DATA_DIR = r"D:\workbudy\projects\485采集\data"

W = 62          # 输出宽度


def banner(title, extra=""):
    print("=" * W)
    print(f"  {title}")
    print(f"  {PORT} @ {BAUD}bps   地址 0x{ADDR:02X}   {extra}")
    print("=" * W)
    print()


def open_port():
    s = serial.Serial(PORT, BAUD, timeout=0.4)
    time.sleep(0.2)
    return s


def read_regs(ser, start, count):
    """读寄存器，返回 (值列表, 原始帧hex)。失败抛异常。"""
    frame = build_read(ADDR, start, count)
    ser.reset_input_buffer()
    ser.write(frame)
    ser.flush()
    time.sleep(0.1)
    raw = ser.read(3 + count * 2 + 2)
    if not raw:
        raise IOError("无应答")
    if not check_crc(raw):
        raise IOError(f"CRC 校验失败: {raw.hex(' ')}")
    return parse_response(raw, count), raw.hex(" ").upper()


def to_signed(x):
    return x - 0x10000 if x >= 0x8000 else x


class CsvLogger:
    """按天写 CSV，表头只写一次。"""

    def __init__(self, tag, fields):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.path = os.path.join(DATA_DIR, f"{tag}_{datetime.now():%Y-%m-%d}.csv")
        self.fields = fields
        if not os.path.exists(self.path) or os.path.getsize(self.path) == 0:
            with open(self.path, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerow(["时间"] + fields)

    def write(self, values):
        with open(self.path, "a", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + values)


def loop(read_once, tag, fields, interval=1.0):
    """主循环：读一次、打印、写 CSV，Ctrl+C 退出。"""
    logger = CsvLogger(tag, fields)
    print(f"数据保存到: {logger.path}")
    print("按 Ctrl+C 停止\n")

    ser = None
    fails = 0
    try:
        while True:
            try:
                if ser is None:
                    ser = open_port()
                values, raw = read_once(ser)
                fails = 0
                logger.write(values)
                print(f"  {datetime.now():%H:%M:%S}   " + "   ".join(values)
                      + f"     [{raw}]")
            except IOError as e:
                fails += 1
                print(f"  {datetime.now():%H:%M:%S}   [!!] {e}")
                if fails == 3:
                    print("\n  连续 3 次读不到。检查：")
                    print("    1. 传感器供电了吗（10~30V）")
                    print("    2. 黄线接 A、蓝线接 B，别接反")
                    print("    3. 这根线接的是这台传感器吗")
                    print()
                try:
                    if ser:
                        ser.close()
                except Exception:
                    pass
                ser = None
            except Exception as e:
                print(f"  {datetime.now():%H:%M:%S}   [!!] {type(e).__name__}: {e}")
                try:
                    if ser:
                        ser.close()
                except Exception:
                    pass
                ser = None
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n已停止。数据在 " + logger.path)
    finally:
        try:
            if ser:
                ser.close()
        except Exception:
            pass
