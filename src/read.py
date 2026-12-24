# -*- coding: utf-8 -*-
"""读一次所有设备，打印结果。

用法：
    python read.py          # 读真实硬件
    python read.py --sim    # 无硬件自测（假数据）
"""
import sys

import config
from modbus485 import DEVICE_TYPES, FakeSerial, ModbusError, open_port, read_device

UNITS = {"humidity": "%RH", "temperature": "℃", "co2": "ppm",
         "lux": "Lux", "noise_db": "dB"}


def fmt(dev, values):
    parts = []
    for k, v in values.items():
        parts.append(f"{k}={v}{UNITS.get(k, '')}")
    return f"[{dev['name']:8s} 0x{dev['addr']:02X}] " + "  ".join(parts)


def main():
    sim = "--sim" in sys.argv
    port, baud = config.PORT, config.BAUD
    if not port and not sim:
        print("config.py 里 PORT 还没填。先跑 python scan.py 查出来。")
        return

    ser = FakeSerial() if sim else open_port(port, baud, timeout=0.5,
                                             databits=config.DATABITS,
                                             parity=config.PARITY,
                                             stopbits=config.STOPBITS)
    print(f"{'[模拟]' if sim else f'{port} @ {baud}bps'}  共 {len(config.DEVICES)} 台设备\n")

    ok = 0
    for dev in config.DEVICES:
        if dev["type"] not in DEVICE_TYPES:
            print(f"{dev['name']}: 未知类型 {dev['type']}")
            continue
        try:
            values = read_device(ser, dev["addr"], dev["type"])
            print("  [OK] " + fmt(dev, values))
            ok += 1
        except ModbusError as e:
            print(f"  [!!] {dev['name']}: {e}")
        except Exception as e:
            print(f"  [!!] {dev['name']}: {type(e).__name__} {e}")

    if not sim:
        ser.close()
    print(f"\n成功 {ok}/{len(config.DEVICES)}")


if __name__ == "__main__":
    main()
