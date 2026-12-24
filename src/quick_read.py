# -*- coding: utf-8 -*-
"""通用读取：把设备 0x0000~0x0007 全部寄存器打出来。

不预设设备类型，谁接上都看得见。
"""
import time

import serial

from modbus485 import build_read, check_crc, parse_response

PORT = "COM3"
BAUD = 4800
ADDR = 1


def main():
    s = serial.Serial(PORT, BAUD, timeout=0.4)
    time.sleep(0.2)

    print(f"串口 {PORT} @ {BAUD}bps   设备地址 0x{ADDR:02X}")
    print("=" * 58)
    print()

    frame = build_read(ADDR, 0, 8)
    s.reset_input_buffer()
    s.write(frame)
    s.flush()
    time.sleep(0.15)
    raw = s.read(40)
    s.close()

    if not raw:
        print("没有应答 —— 检查接线 / 供电 / 地址")
        return

    print(f"发送: {frame.hex(' ').upper()}")
    print(f"接收: {raw.hex(' ').upper()}")
    print(f"CRC : {'通过' if check_crc(raw) else '失败'}")
    print()

    try:
        v = parse_response(raw, 8)
    except Exception as e:
        print("解析失败:", e)
        return

    print("寄存器明细")
    print("-" * 58)
    names = {
        0: "湿度 / 噪声 / CO2 等主值",
        1: "温度",
        2: "CO2 或 光照",
        3: "光照(高)",
        6: "光照(百Lux)",
    }
    for i, x in enumerate(v):
        t = (x - 0x10000) if x >= 0x8000 else x
        note = names.get(i, "")
        print(f"  0x{i:04X}  {x:6d}   /10 = {t/10:8.1f}   {note}")
    print("-" * 58)
    print()
    print("常见设备判读：")
    print("  温湿度   0x0000=湿度x10  0x0001=温度x10")
    print("  CO2      0x0002=浓度ppm")
    print("  噪声     0x0000=分贝x10")
    print("  光照     0x0006=百Lux (x100 得 Lux)")


if __name__ == "__main__":
    main()
