# -*- coding: utf-8 -*-
"""噪声传感器 —— 接 A3/B3 那台。

寄存器: 0x0000 噪声x10 (dB)，量程 30~130
"""
from common import banner, loop, read_regs

TITLE = "噪声传感器"


def read_once(ser):
    v, raw = read_regs(ser, 0x0000, 1)
    db = v[0] / 10
    note = "  <- 超量程" if db > 130 else ""
    return [f"噪声 {db:6.1f} dB{note}"], raw


if __name__ == "__main__":
    banner(TITLE, "寄存器 0x0000   量程 30~130dB")
    loop(read_once, "噪声", ["噪声(dB)"], interval=0.5)
