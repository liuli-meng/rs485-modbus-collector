# -*- coding: utf-8 -*-
"""温湿度传感器 —— 接 A2/B2 那台。

寄存器: 0x0000 湿度x10   0x0001 温度x10
"""
from common import banner, loop, read_regs, to_signed

TITLE = "温湿度传感器"


def read_once(ser):
    v, raw = read_regs(ser, 0x0000, 2)
    humi = v[0] / 10
    temp = to_signed(v[1]) / 10
    return [f"湿度 {humi:5.1f}%RH", f"温度 {temp:5.1f}℃"], raw


if __name__ == "__main__":
    banner(TITLE, "寄存器 0x0000~0x0001")
    loop(read_once, "温湿度", ["湿度(%RH)", "温度(℃)"], interval=1.0)
