# -*- coding: utf-8 -*-
"""CO2 温湿度传感器 —— 接 A1/B1 那台。

寄存器: 0x0000 湿度x10   0x0001 温度x10   0x0002 CO2浓度(ppm)
"""
from common import banner, loop, read_regs, to_signed

TITLE = "CO2 温湿度传感器"


def read_once(ser):
    v, raw = read_regs(ser, 0x0000, 3)
    humi = v[0] / 10
    temp = to_signed(v[1]) / 10
    co2 = v[2]
    return [f"湿度 {humi:5.1f}%RH", f"温度 {temp:5.1f}℃", f"CO2 {co2:5d}ppm"], raw


if __name__ == "__main__":
    banner(TITLE, "寄存器 0x0000~0x0002")
    loop(read_once, "CO2", ["湿度(%RH)", "温度(℃)", "CO2(ppm)"], interval=2.0)
