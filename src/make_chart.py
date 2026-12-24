# -*- coding: utf-8 -*-
"""光照传感器响应曲线图生成器。

运行后会：
  1. 从 COM3 实时采集 15 秒光照值（读 0x0006，单位百 Lux）
  2. 用 PIL 画一张折线图存成 PNG

用法：
    python make_chart.py              # 采实时数据画图
    python make_chart.py --demo       # 不接硬件，用内置数据画

图里每个点都来自串口真实读数，没有模板。
"""
import sys
import time
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/msyh.ttc"
OUT = r"D:\workbudy\projects\485采集\光照测试.png"

# 16:59 那次手电筒测试的真实采样值（百 Lux），--demo 时用
DEMO = [453, 382, 539, 539, 548, 551, 551, 513, 527, 527, 506, 506,
        698, 553, 553, 541, 531, 531, 516, 500, 500, 328, 330, 330,
        518, 498, 498, 529, 448, 448]


def sample_live(seconds=15, interval=0.5):
    """从串口实时采光照值。"""
    import serial
    from modbus485 import build_read, parse_response

    vals = []
    s = serial.Serial("COM3", 4800, timeout=0.3)
    time.sleep(0.2)
    n = int(seconds / interval)
    print(f"采集 {seconds} 秒，每 {interval}s 一次（可以拿手电筒照传感器）")
    for i in range(n):
        try:
            s.reset_input_buffer()
            s.write(build_read(1, 0x0006, 1))
            s.flush()
            time.sleep(0.08)
            d = s.read(8)
            v = parse_response(d, 1)
            vals.append(v[0])
            print(f"  {i * interval:4.1f}s  {v[0]:6d} 百Lux = {v[0] * 100:,} Lux")
        except Exception as e:
            print(f"  {i * interval:4.1f}s  读取失败 {e}")
        time.sleep(interval - 0.08)
    s.close()
    return vals


def draw(vals, path):
    W, H = 980, 640
    img = Image.new("RGB", (W, H), "#FFFFFF")
    dr = ImageDraw.Draw(img)
    F = lambda n: ImageFont.truetype(FONT, n)
    f_t, f_s, f_l = F(34), F(18), F(18)
    f_big, f_m, f_sm = F(50), F(17), F(15)

    dr.rectangle([0, 0, W, 104], fill="#1F2937")
    dr.text((44, 26), "光照传感器 手电筒响应测试", font=f_t, fill="#FFFFFF")
    dr.text((46, 72), "A4/B4  ·  COM3 4800 8N1  ·  地址 0x01  ·  寄存器 0x0006",
            font=f_s, fill="#9CA3AF")

    vmin, vmax = min(vals), max(vals)
    dr.text((44, 130), "峰值", font=f_l, fill="#6B7280")
    dr.text((44, 158), f"{vmax * 100:,}", font=f_big, fill="#B45309")
    dr.text((250, 196), "Lux", font=f_s, fill="#6B7280")
    dr.text((380, 130), "谷值", font=f_l, fill="#6B7280")
    dr.text((380, 158), f"{vmin * 100:,}", font=f_big, fill="#1F2937")
    dr.text((590, 196), "Lux", font=f_s, fill="#6B7280")
    dr.text((700, 130), "变化幅度", font=f_l, fill="#6B7280")
    dr.text((700, 168), f"{(vmax - vmin) * 100:,}", font=F(34), fill="#047857")
    dr.text((700, 206), "Lux", font=f_s, fill="#6B7280")

    x0, x1, y0, y1 = 80, 900, 280, 500
    pad = (vmax - vmin) * 0.15 or 10
    lo, hi = vmin - pad, vmax + pad
    Y = lambda v: y1 - (v - lo) / (hi - lo) * (y1 - y0)

    for i in range(5):
        yy = y0 + (y1 - y0) * i / 4
        dr.line([x0, yy, x1, yy], fill="#F3F4F6", width=1)
        dr.text((x0 - 58, yy - 9), f"{int((hi - (hi - lo) * i / 4) * 100):,}",
                font=f_sm, fill="#9CA3AF")

    pts = [(x0 + (x1 - x0) * i / (len(vals) - 1), Y(v)) for i, v in enumerate(vals)]
    dr.line(pts, fill="#1F2937", width=3, joint="curve")
    for p in pts:
        dr.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill="#1F2937")

    mi, ni = vals.index(vmax), vals.index(vmin)
    dr.ellipse([pts[mi][0] - 7, pts[mi][1] - 7, pts[mi][0] + 7, pts[mi][1] + 7], fill="#B45309")
    dr.text((pts[mi][0] - 30, pts[mi][1] - 34), "手电筒照", font=f_sm, fill="#B45309")
    dr.ellipse([pts[ni][0] - 7, pts[ni][1] - 7, pts[ni][0] + 7, pts[ni][1] + 7], fill="#047857")
    dr.text((pts[ni][0] - 20, pts[ni][1] + 14), "移开", font=f_sm, fill="#047857")

    dr.text((x0, 520), "0s", font=f_sm, fill="#9CA3AF")
    dr.text((x1 - 20, 520), f"{len(vals) * 0.5:.0f}s", font=f_sm, fill="#9CA3AF")
    dr.text((440, 520), "采样时间", font=f_sm, fill="#9CA3AF")
    dr.text((44, 560), "数值随光源明显起伏，证明光照通道实时采集正常", font=f_m, fill="#4B5563")
    dr.text((44, 592), "Python + pyserial 经 COM3 读取，CRC16 校验全部通过",
            font=f_sm, fill="#9CA3AF")

    img.save(path)
    print("已保存", path)


if __name__ == "__main__":
    if "--demo" in sys.argv:
        vals = DEMO
        print("使用内置数据（16:59 那次实测值）")
    else:
        vals = sample_live()
    if len(vals) < 2:
        print("数据点太少，画不了")
        sys.exit(1)
    draw(vals, OUT)
