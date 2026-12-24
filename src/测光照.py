# -*- coding: utf-8 -*-
"""光照传感器 —— 接 A4/B4 那台。

寄存器: 0x0006 光照(百Lux)，乘 100 得 Lux
       （0x0000/0x0001 是湿温度，单光照型号恒为 0）
"""
from common import banner, loop, read_regs

TITLE = "光照传感器"


def read_once(ser):
    v, raw = read_regs(ser, 0x0006, 1)
    lux = v[0] * 100
    return [f"光照 {lux:8d} Lux"], raw


if __name__ == "__main__":
    banner(TITLE, "寄存器 0x0006   单位百Lux")
    loop(read_once, "光照", ["光照(Lux)"], interval=1.0)
