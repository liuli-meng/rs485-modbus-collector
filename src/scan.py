# -*- coding: utf-8 -*-
"""扫串口：列出所有 COM 口，逐个波特率 + 地址尝试，找出活着的设备。

用法：
    python scan.py                 # 全自动
    python scan.py COM3            # 只扫指定口
"""
import sys
import time

import serial
from serial.tools import list_ports

import config
from modbus485 import ModbusError, build_read, check_crc, open_port

# 扫描时只读 2 个寄存器（温湿度帧），能回话就说明通了
PROBE_ADDRS = list(range(1, 9)) + [0xFE, 0xFF]   # 太广会慢，先扫 1~8


def list_com_ports():
    ports = list(list_ports.comports())
    if not ports:
        print("！没找到任何串口。USB 转 485 插了吗？CH340 驱动装了吗？")
        return []
    print("检测到以下串口：")
    for p in ports:
        print(f"  {p.device:8s}  {p.description}")
    return [p.device for p in ports]


def probe(ser, addr):
    """发一帧读温湿度，看有没有合法应答。"""
    ser.reset_input_buffer()
    ser.write(build_read(addr, 0, 2))
    ser.flush()
    time.sleep(0.06)
    data = ser.read(64)
    if not data:
        return None
    if len(data) >= 5 and check_crc(data):
        return data
    return b"RAW:" + data     # 有回但 CRC 不对，说明波特率/格式有问题


def main():
    targets = [sys.argv[1]] if len(sys.argv) > 1 else list_com_ports()
    if not targets:
        return

    found = []
    for port in targets:
        print(f"\n==== 扫描 {port} ====")
        for baud in config.SCAN_BAUDS:
            try:
                ser = open_port(port, baud, timeout=0.15)
            except Exception as e:
                print(f"  [{baud}] 打不开: {e}")
                break
            hit = False
            for addr in PROBE_ADDRS:
                try:
                    r = probe(ser, addr)
                except Exception as e:
                    print(f"  [{baud}] 读取异常: {e}")
                    continue
                if r is None:
                    continue
                if r.startswith(b"RAW:"):
                    print(f"  [{baud}] 地址 {addr:#04x} 有数据但 CRC 不符: {r[4:].hex(' ')}")
                else:
                    print(f"  [OK] 命中  {port} @ {baud}bps  地址 0x{addr:02X}  应答 {r.hex(' ')}")
                    found.append((port, baud, addr))
                    hit = True
            ser.close()
            if hit:
                break

    print("\n" + "=" * 50)
    if found:
        print("扫描结果，把下面的值填进 config.py：")
        for port, baud, addr in found:
            print(f"  PORT = \"{port}\"   BAUD = {baud}   地址 = 0x{addr:02X}")
    else:
        print("没扫到任何设备。按顺序排查：")
        print("  1. 传感器供电了吗（10~30V DC，不是 5V）")
        print("  2. A/B 两根线是不是接反了（黄=A 蓝=B），对调再扫")
        print("  3. 设备管理器里 COM 口有没有黄色感叹号（驱动没装好）")
        print("  4. 地址可能不在 1~8，用 485参数配置软件 的\"测试波特率\"按钮扫")


if __name__ == "__main__":
    main()
