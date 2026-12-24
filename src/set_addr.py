# -*- coding: utf-8 -*-
"""改设备地址 / 波特率。

用法：
    python set_addr.py            # 交互式
    python set_addr.py 1 2        # 把地址 1 改成 2
    python set_addr.py 1 2 9600   # 顺便把波特率改成 9600

改完必须断电重启设备，新地址才生效。
"""
import sys
import time

import config
from modbus485 import (ModbusError, add_crc, build_read, build_write,
                       open_port, parse_response)

REG_ADDR = 0x07D0
REG_BAUD = 0x07D1

# 波特率寄存器编码（普锐森社/仁科通用）
BAUD_CODE = {1200: 7, 2400: 0, 4800: 1, 9600: 2,
             19200: 3, 38400: 4, 57600: 5, 115200: 6}


def read_current(ser, addr):
    """读当前地址和波特率编码。"""
    frame = build_read(addr, REG_ADDR, 2)
    ser.reset_input_buffer()
    ser.write(frame)
    ser.flush()
    time.sleep(0.15)
    data = ser.read(16)
    if not data:
        return None
    try:
        v = parse_response(data, 2)
        return v[0], v[1]
    except ModbusError:
        return None


def write_reg(ser, addr, reg, value):
    """写单个寄存器，返回 True 表示设备确认。"""
    frame = build_write(addr, reg, value)
    ser.reset_input_buffer()
    ser.write(frame)
    ser.flush()
    time.sleep(0.15)
    data = ser.read(16)
    print(f"  发送: {frame.hex(' ').upper()}")
    if not data:
        print("  没有应答")
        return False
    print(f"  应答: {data.hex(' ').upper()}")
    # 设备正常会原样回显同一帧
    return data == frame


def main():
    port = config.PORT
    baud = config.BAUD
    if not port:
        print("config.py 里 PORT 没填")
        return

    if len(sys.argv) >= 3:
        old, new = int(sys.argv[1]), int(sys.argv[2])
        new_baud = int(sys.argv[3]) if len(sys.argv) > 3 else None
    else:
        print(f"串口 {port} @ {baud}bps")
        old = int(input("当前地址（一般是 1）: ") or 1)
        new = int(input("要改成几（1~254）: ") or 2)
        b = input("新波特率（直接回车=不改）: ").strip()
        new_baud = int(b) if b else None

    if not 1 <= new <= 254:
        print("地址必须是 1~254")
        return

    ser = open_port(port, baud, timeout=0.5,
                    databits=config.DATABITS, parity=config.PARITY,
                    stopbits=config.STOPBITS)
    print()

    cur = read_current(ser, old)
    if cur is None:
        print(f"地址 {old} 没有应答。检查接线/波特率。")
        ser.close()
        return
    print(f"当前状态: 地址={cur[0]}  波特率编码={cur[1]}")

    print(f"\n[1/2] 把地址 {old} -> {new}")
    ok = write_reg(ser, old, REG_ADDR, new)
    if not ok:
        print("写地址失败，中止。")
        ser.close()
        return
    print("  地址已写入")

    if new_baud:
        code = BAUD_CODE.get(new_baud)
        if code is None:
            print(f"  不支持的波特率 {new_baud}")
        else:
            print(f"\n[2/2] 把波特率 -> {new_baud} (编码 {code})")
            write_reg(ser, old, REG_BAUD, code)

    ser.close()
    print()
    print("=" * 50)
    print(f"完成。现在必须给设备断电再上电（拔掉 24V 电源几秒）。")
    print(f"重启后用新地址 {new} 通信，记得改 config.py 里的 addr 或 BAUD。")


if __name__ == "__main__":
    main()
