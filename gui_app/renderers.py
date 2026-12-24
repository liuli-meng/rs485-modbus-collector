# -*- coding: utf-8 -*-
"""高颜值仪表与图表渲染器（Pillow 2x 超采样抗锯齿）：渐变、刻度、玻璃高光、发光点。"""
from __future__ import annotations

import math
import os
from typing import Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .models import SensorConfig

_FONT_CACHE = {}
_FONT_PATHS_BOLD = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
]
_FONT_PATHS_REG = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for p in (_FONT_PATHS_BOLD if bold else _FONT_PATHS_REG):
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, size)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) != 6:
        return (14, 165, 233)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _mix(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = _clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _accent(sensor: SensorConfig, value: Optional[float], has_error: bool) -> Tuple[int, int, int]:
    if has_error:
        return (148, 163, 184)
    if value is not None and value >= sensor.alarm_high:
        return (239, 68, 68)
    return _hex_rgb(sensor.color)


def _draw_centered_text(draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, font, fill) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), text, font=font, fill=fill)


def _composite_masked(base: Image.Image, overlay: Image.Image, mask: Image.Image) -> Image.Image:
    alpha = ImageChops.multiply(overlay.getchannel("A"), mask)
    tmp = overlay.copy()
    tmp.putalpha(alpha)
    return Image.alpha_composite(base, tmp)


def _v_gradient(size: Tuple[int, int], top_rgba: Tuple[int, int, int, int], bot_rgba: Tuple[int, int, int, int]) -> Image.Image:
    """生成平滑垂直渐变图（通过 1px 宽缩放，速度极快）。"""
    strip = Image.new("RGBA", (1, max(2, size[1])))
    px = strip.load()
    h = strip.height - 1
    for y in range(strip.height):
        t = y / h
        px[0, y] = (
            int(top_rgba[0] + (bot_rgba[0] - top_rgba[0]) * t),
            int(top_rgba[1] + (bot_rgba[1] - top_rgba[1]) * t),
            int(top_rgba[2] + (bot_rgba[2] - top_rgba[2]) * t),
            int(top_rgba[3] + (bot_rgba[3] - top_rgba[3]) * t),
        )
    return strip.resize(size, Image.Resampling.BILINEAR)


def _h_gradient(size: Tuple[int, int], left_rgba: Tuple[int, int, int, int], right_rgba: Tuple[int, int, int, int]) -> Image.Image:
    strip = Image.new("RGBA", (max(2, size[0]), 1))
    px = strip.load()
    w = strip.width - 1
    for x in range(strip.width):
        t = x / w
        px[x, 0] = (
            int(left_rgba[0] + (right_rgba[0] - left_rgba[0]) * t),
            int(left_rgba[1] + (right_rgba[1] - left_rgba[1]) * t),
            int(left_rgba[2] + (right_rgba[2] - left_rgba[2]) * t),
            int(left_rgba[3] + (right_rgba[3] - left_rgba[3]) * t),
        )
    return strip.resize(size, Image.Resampling.BILINEAR)


def make_logo_image(size: int = 40) -> Image.Image:
    """生成简洁现代的 RS485 脉冲图标（用于顶部栏与 .ico）。"""
    s = 4
    S = size * s
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = _v_gradient((S, S), (14, 165, 233, 255), (37, 99, 235, 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.24), fill=255)
    img = _composite_masked(img, grad, mask)
    d = ImageDraw.Draw(img, "RGBA")
    # 简洁脉冲折线
    pts = [
        (S * 0.16, S * 0.56),
        (S * 0.31, S * 0.56),
        (S * 0.41, S * 0.28),
        (S * 0.54, S * 0.74),
        (S * 0.66, S * 0.42),
        (S * 0.74, S * 0.56),
        (S * 0.84, S * 0.56),
    ]
    d.line(pts, fill=(255, 255, 255, 250), width=max(4, int(S * 0.085)), joint="curve")
    # 顶部小节点光点
    d.ellipse((S * 0.36, S * 0.23, S * 0.46, S * 0.33), fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_wave_ball(
    sensor: SensorConfig,
    value: Optional[float],
    ratio: float,
    phase: float,
    size: Tuple[int, int],
    has_error: bool = False,
) -> Image.Image:
    """升级版圆形水波球：精密外刻度环 + 双层渐变波浪 + 玻璃高光弧 + 动态数值。"""
    s = 2
    W, H = max(240, size[0] * s), max(180, size[1] * s)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    accent = _accent(sensor, value, has_error)
    light_acc = _mix(accent, (255, 255, 255), 0.38)
    deep_acc = _mix(accent, (15, 23, 42), 0.18)

    diam = max(140, min(W, H) - 48)
    r = diam / 2
    cx, cy = W / 2, H / 2

    # 柔和外光晕（不透明混白，避免转 RGB 时出现黑边）
    halo_r = r + 22
    draw.ellipse((cx - halo_r, cy - halo_r, cx + halo_r, cy + halo_r), fill=(*_mix(accent, (255, 255, 255), 0.93), 255))

    # 精密 36 刻度外圈
    tick_r_in = r + 12
    tick_r_out = r + 18
    for i in range(36):
        ang = math.radians(i * 10 - 90)
        is_major = i % 3 == 0
        tr_out = tick_r_out + (4 if is_major else 0)
        x0, y0 = cx + tick_r_in * math.cos(ang), cy + tick_r_in * math.sin(ang)
        x1, y1 = cx + tr_out * math.cos(ang), cy + tr_out * math.sin(ang)
        col = (*accent, 190) if (value is not None and i / 36.0 <= _clamp(ratio)) else (203, 213, 225, 210)
        draw.line([(x0, y0), (x1, y1)], fill=col, width=3 if is_major else 2)

    # 底环与玻璃内底
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(248, 250, 252, 255), outline=(226, 232, 240, 255), width=7)

    # 进度外环弧
    if value is not None:
        arc_r = r + 2
        extent = 360.0 * _clamp(ratio)
        if extent > 1:
            draw.arc((cx - arc_r, cy - arc_r, cx + arc_r, cy + arc_r), start=-90, end=-90 + extent, fill=(*accent, 255), width=7)

    # 圆形裁剪区水波
    ir = int(r - 10)
    fill_r = 0.24 if value is None else (0.14 + 0.74 * _clamp(ratio))
    top_y, bot_y = cy - ir, cy + ir
    water_y = bot_y - (ir * 2) * fill_r
    amp = 8.0 + 3.0 * math.sin(phase * 0.5)
    left_x, right_x = int(cx - ir - 4), int(cx + ir + 4)

    # 后层淡波浪
    back_mask = Image.new("L", (W, H), 0)
    pts_back = [(left_x, bot_y + 10)]
    for x in range(left_x, right_x + 5, 5):
        pts_back.append((x, water_y + math.sin((x - left_x) * 0.024 + phase + 1.6) * (amp * 0.92) - 5))
    pts_back.append((right_x, bot_y + 10))
    ImageDraw.Draw(back_mask).polygon(pts_back, fill=255)
    sphere_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sphere_mask).ellipse((cx - ir, cy - ir, cx + ir, cy + ir), fill=255)
    back_clip = ImageChops.multiply(back_mask, sphere_mask)
    back_grad = _v_gradient((W, H), (*light_acc, 125), (*accent, 155))
    img = _composite_masked(img, back_grad, back_clip)

    # 前层主渐变波浪
    front_mask = Image.new("L", (W, H), 0)
    pts_front = [(left_x, bot_y + 10)]
    crest = []
    for x in range(left_x, right_x + 5, 5):
        y = water_y + math.sin((x - left_x) * 0.027 - phase * 1.25) * amp
        pts_front.append((x, y))
        crest.append((x, y))
    pts_front.append((right_x, bot_y + 10))
    ImageDraw.Draw(front_mask).polygon(pts_front, fill=255)
    front_clip = ImageChops.multiply(front_mask, sphere_mask)
    front_grad = _v_gradient((W, H), (*accent, 220), (*deep_acc, 240))
    img = _composite_masked(img, front_grad, front_clip)

    # 液面高光 + 球面玻璃反光弧
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov, "RGBA")
    if len(crest) >= 2:
        od.line(crest, fill=(255, 255, 255, 195), width=3)
    # 几颗微气泡点缀
    for bx_f, by_f, br in [(-0.34, 0.42, 6), (0.28, 0.56, 5), (-0.12, 0.68, 4)]:
        by_pos = bot_y - (ir * 2) * (fill_r * by_f)
        if by_pos > water_y + 16:
            od.ellipse((cx + ir * bx_f - br, by_pos - br, cx + ir * bx_f + br, by_pos + br), fill=(255, 255, 255, 65))
    # 左上玻璃反光弧
    shine_r = ir - 14
    od.arc((cx - shine_r, cy - shine_r, cx + shine_r, cy + shine_r), start=205, end=255, fill=(255, 255, 255, 120), width=9)
    img = _composite_masked(img, ov, sphere_mask)

    draw = ImageDraw.Draw(img, "RGBA")

    def _text_col_at(ty: float, is_val: bool = False):
        if ty > water_y + 5:
            return (255, 255, 255, 255)
        return (15, 23, 42, 255) if is_val else (100, 116, 139, 255)

    val_str = "--" if value is None else sensor.format_value(value)
    _draw_centered_text(draw, cx, cy - 62, "实时值", _get_font(24, bold=True), _text_col_at(cy - 62))
    v_size = 58 if len(val_str) <= 5 else 46
    _draw_centered_text(draw, cx, cy - 2, val_str, _get_font(v_size, bold=True), _text_col_at(cy - 2, is_val=True))
    _draw_centered_text(draw, cx, cy + 54, sensor.unit, _get_font(22, bold=True), _text_col_at(cy + 54))

    return img.resize(size, Image.Resampling.LANCZOS)


def render_tank_bar(
    sensor: SensorConfig,
    value: Optional[float],
    ratio: float,
    phase: float,
    size: Tuple[int, int],
    has_error: bool = False,
) -> Image.Image:
    """升级版竖直液位槽：渐变液体 + 精致斜纹 + 玻璃高光 + 阈值胶囊 + 进度条。"""
    s = 2
    W, H = max(260, size[0] * s), max(180, size[1] * s)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    accent = _accent(sensor, value, has_error)
    light_acc = _mix(accent, (255, 255, 255), 0.30)
    deep_acc = _mix(accent, (15, 23, 42), 0.16)

    tw = int(min(156, max(110, W * 0.22)))
    th = int(max(150, H - 58))
    tx0 = int(W * 0.30 - tw / 2)
    ty0 = int((H - th) / 2)
    tx1, ty1 = tx0 + tw, ty0 + th

    # 槽体柔和外描边与内底（不透明混白，避免转 RGB 出现黑边）
    draw.rounded_rectangle((tx0 - 6, ty0 - 6, tx1 + 6, ty1 + 6), radius=24, fill=(*_mix(accent, (255, 255, 255), 0.90), 255))
    draw.rounded_rectangle((tx0, ty0, tx1, ty1), radius=20, fill=(248, 250, 252, 255), outline=(203, 213, 225, 255), width=4)

    ix0, iy0, ix1, iy1 = tx0 + 7, ty0 + 7, tx1 - 7, ty1 - 7
    fill_r = 0.08 if value is None else max(0.06, _clamp(ratio))
    surf_y = iy1 - (iy1 - iy0) * fill_r
    amp = 5.5

    pts = [(ix0, iy1 + 6)]
    crest = []
    for x in range(ix0, ix1 + 5, 5):
        y = surf_y + math.sin((x - ix0) * 0.05 + phase * 1.15) * amp
        pts.append((x, y))
        crest.append((x, y))
    pts.append((ix1, iy1 + 6))

    tank_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(tank_mask).rounded_rectangle((ix0, iy0, ix1, iy1), radius=14, fill=255)
    wave_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(wave_mask).polygon(pts, fill=255)
    liq_clip = ImageChops.multiply(tank_mask, wave_mask)

    liq_grad = _v_gradient((W, H), (*light_acc, 235), (*deep_acc, 245))
    img = _composite_masked(img, liq_grad, liq_clip)

    # 精致斜纹肌理
    stripe_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stripe_layer, "RGBA")
    sy = iy1 + tw
    while sy > surf_y - tw:
        sd.line([(ix0 - 12, sy), (ix1 + 12, sy - tw * 0.8)], fill=(255, 255, 255, 38), width=5)
        sy -= 26
    img = _composite_masked(img, stripe_layer, liq_clip)

    # 液面高光 + 玻璃竖向反光
    glass_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glass_layer, "RGBA")
    if len(crest) >= 2:
        gd.line(crest, fill=(255, 255, 255, 215), width=4)
    gd.rounded_rectangle((ix0 + 10, iy0 + 10, ix0 + 22, iy1 - 10), radius=6, fill=(255, 255, 255, 48))
    img = _composite_masked(img, glass_layer, tank_mask)

    draw = ImageDraw.Draw(img, "RGBA")

    # 报警阈值红线
    span = max(1e-6, sensor.max_val - sensor.min_val)
    a_ratio = _clamp((sensor.alarm_high - sensor.min_val) / span)
    ay = iy1 - (iy1 - iy0) * a_ratio
    dx = tx0 - 12
    while dx < tx1 + 12:
        draw.line([(dx, ay), (min(dx + 11, tx1 + 12), ay)], fill=(239, 68, 68, 255), width=4)
        dx += 19

    # 左侧刻度
    f_tick = _get_font(19)
    for i in range(5):
        frac = i / 4.0
        ky = iy1 - (iy1 - iy0) * frac
        v_tick = int(round(sensor.min_val + span * frac))
        draw.line([(tx0 - 11, ky), (tx0 - 2, ky)], fill=(148, 163, 184, 255), width=3)
        t_str = f"{v_tick}"
        bb = draw.textbbox((0, 0), t_str, font=f_tick)
        draw.text((tx0 - 18 - (bb[2] - bb[0]), ky - (bb[3] - bb[1]) / 2 - bb[1]), t_str, font=f_tick, fill=(100, 116, 139, 255))

    # 右侧信息面板
    rx = tx1 + 52
    rw = max(180, W - rx - 30)
    val_str = "--" if value is None else sensor.format_value(value)
    pct = 0 if value is None else int(round(_clamp(ratio) * 100))
    is_alarm = value is not None and value >= sensor.alarm_high
    v_color = (220, 38, 38, 255) if is_alarm else (15, 23, 42, 255)

    draw.text((rx, H * 0.19), "实时值", font=_get_font(24, bold=True), fill=(100, 116, 139, 255))
    v_size = 68 if len(val_str) <= 5 else 52
    draw.text((rx, H * 0.30), val_str, font=_get_font(v_size, bold=True), fill=v_color)

    draw.text((rx, H * 0.54), f"{sensor.unit}  ·  占量程 {pct}%", font=_get_font(22, bold=True), fill=(71, 85, 105, 255))

    # 迷你进度条
    bx0, by0, bx1, by1 = rx, int(H * 0.65), rx + min(260, rw), int(H * 0.65) + 14
    draw.rounded_rectangle((bx0, by0, bx1, by1), radius=7, fill=(226, 232, 240, 255))
    if value is not None and pct > 0:
        fw = max(14, int((bx1 - bx0) * _clamp(ratio)))
        draw.rounded_rectangle((bx0, by0, bx0 + fw, by1), radius=7, fill=(*accent, 255))

    # 告警阈值胶囊标签
    badge_txt = f"{'超阈值告警' if is_alarm else '告警阈值'}  {sensor.alarm_high:g} {sensor.unit}"
    f_b = _get_font(20, bold=True)
    bb = draw.textbbox((0, 0), badge_txt, font=f_b)
    bw = bb[2] - bb[0] + 28
    bh = 38
    pill_y = int(H * 0.74)
    bg_p = (254, 226, 226, 255) if is_alarm else (241, 245, 249, 255)
    fg_p = (220, 38, 38, 255) if is_alarm else (100, 116, 139, 255)
    draw.rounded_rectangle((rx, pill_y, rx + bw, pill_y + bh), radius=19, fill=bg_p)
    draw.text((rx + 14 - bb[0], pill_y + (bh - (bb[3] - bb[1])) / 2 - bb[1]), badge_txt, font=f_b, fill=fg_p)

    return img.resize(size, Image.Resampling.LANCZOS)


def render_arc_gauge(
    sensor: SensorConfig,
    value: Optional[float],
    ratio: float,
    phase: float,
    size: Tuple[int, int],
    has_error: bool = False,
) -> Image.Image:
    """升级版圆弧仪表盘：精密刻度 + 柔和中心圆盘 + 告警分段 + 发光圆点。"""
    s = 2
    W, H = max(240, size[0] * s), max(180, size[1] * s)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    accent = _accent(sensor, value, has_error)
    r = max(112, min(W * 0.34, H * 0.56) - 10)
    cx = W / 2
    cy = H * 0.62
    bbox = (cx - r, cy - r, cx + r, cy + r)

    start_ang = 148.0
    sweep = 244.0

    # 中心柔和圆底
    cr = r - 48
    draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=(248, 250, 252, 255))

    # 轨道底色
    draw.arc(bbox, start=start_ang, end=start_ang + sweep, fill=(226, 232, 240, 255), width=26)

    # 警戒段浅红
    span = max(1e-6, sensor.max_val - sensor.min_val)
    a_ratio = _clamp((sensor.alarm_high - sensor.min_val) / span)
    draw.arc(bbox, start=start_ang + sweep * a_ratio, end=start_ang + sweep, fill=(254, 202, 202, 255), width=26)

    # 精密内刻度
    num_ticks = 20
    for i in range(num_ticks + 1):
        frac = i / num_ticks
        ang = math.radians(start_ang + sweep * frac)
        is_major = i % 5 == 0
        r_in = r - (44 if is_major else 39)
        r_out = r - 31
        col = (*accent, 210) if (value is not None and frac <= _clamp(ratio)) else (203, 213, 225, 255)
        draw.line(
            [(cx + r_in * math.cos(ang), cy + r_in * math.sin(ang)), (cx + r_out * math.cos(ang), cy + r_out * math.sin(ang))],
            fill=col,
            width=4 if is_major else 2,
        )

    # 当前值高亮弧与发光圆点
    if value is not None:
        end_cur = start_ang + sweep * _clamp(ratio)
        if end_cur - start_ang > 1:
            draw.arc(bbox, start=start_ang, end=end_cur, fill=(*accent, 255), width=26)
        ang_rad = math.radians(end_cur)
        mid_r = r - 13
        px = cx + mid_r * math.cos(ang_rad)
        py = cy + mid_r * math.sin(ang_rad)
        # 发光光圈（用混白不透明颜色确保边缘柔和无黑晕）
        draw.ellipse((px - 26, py - 26, px + 26, py + 26), fill=(*_mix(accent, (255, 255, 255), 0.72), 255))
        draw.ellipse((px - 17, py - 17, px + 17, py + 17), fill=(*accent, 255), outline=(255, 255, 255, 255), width=5)

    val_str = "--" if value is None else sensor.format_value(value)
    is_alarm = value is not None and value >= sensor.alarm_high
    v_col = (220, 38, 38, 255) if is_alarm else (15, 23, 42, 255)

    _draw_centered_text(draw, cx, cy - 56, "实时值", _get_font(22, bold=True), (100, 116, 139, 255))
    v_size = 58 if len(val_str) <= 5 else 46
    _draw_centered_text(draw, cx, cy - 2, val_str, _get_font(v_size, bold=True), v_col)
    _draw_centered_text(draw, cx, cy + 48, sensor.unit, _get_font(22, bold=True), (100, 116, 139, 255))

    # 最小 / 阈值 / 最大刻度标注
    f_mm = _get_font(19, bold=True)
    lr = math.radians(start_ang)
    rr = math.radians(start_ang + sweep)
    _draw_centered_text(draw, cx + (r - 12) * math.cos(lr), cy + (r - 12) * math.sin(lr) + 34, f"{sensor.min_val:g}", f_mm, (148, 163, 184, 255))
    _draw_centered_text(draw, cx + (r - 12) * math.cos(rr), cy + (r - 12) * math.sin(rr) + 34, f"{sensor.max_val:g}", f_mm, (239, 68, 68, 200))

    return img.resize(size, Image.Resampling.LANCZOS)


def render_spark_chart(
    sensor: SensorConfig,
    value: Optional[float],
    history: Sequence[float],
    size: Tuple[int, int],
    has_error: bool = False,
) -> Image.Image:
    """升级版实时趋势折线图：垂直渐变面积 + Y轴刻度 + 阈值线 + 统计胶囊。"""
    s = 2
    W, H = max(260, size[0] * s), max(180, size[1] * s)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    accent = _accent(sensor, value, has_error)
    val_str = "--" if value is None else sensor.format_value(value)
    is_alarm = value is not None and value >= sensor.alarm_high
    v_col = (220, 38, 38, 255) if is_alarm else (15, 23, 42, 255)

    draw.text((22, 4), "实时值", font=_get_font(21, bold=True), fill=(100, 116, 139, 255))
    draw.text((22, 32), f"{val_str}", font=_get_font(48, bold=True), fill=v_col)
    v_bb = draw.textbbox((22, 32), val_str, font=_get_font(48, bold=True))
    draw.text((v_bb[2] + 10, 50), sensor.unit, font=_get_font(24, bold=True), fill=(100, 116, 139, 255))

    # 右上角最值胶囊
    if history:
        mn, mx = min(history), max(history)
        badge = f"低 {mn:g}  ·  高 {mx:g}"
        fb = _get_font(19, bold=True)
        bb = draw.textbbox((0, 0), badge, font=fb)
        bw, bh = bb[2] - bb[0] + 24, 34
        bx = W - 22 - bw
        draw.rounded_rectangle((bx, 42, bx + bw, 42 + bh), radius=17, fill=(241, 245, 249, 255))
        draw.text((bx + 12 - bb[0], 42 + (bh - (bb[3] - bb[1])) / 2 - bb[1]), badge, font=fb, fill=(71, 85, 105, 255))

    cx0, cy0, cx1, cy1 = 86, 106, W - 22, H - 22
    draw.rounded_rectangle((cx0, cy0, cx1, cy1), radius=16, fill=(248, 250, 252, 255), outline=(226, 232, 240, 255), width=2)

    span = max(1e-6, sensor.max_val - sensor.min_val)
    ft = _get_font(17)
    for i in range(5):
        frac = i / 4.0
        gy = cy1 - (cy1 - cy0) * frac
        v_tick = sensor.min_val + span * frac
        lbl = f"{int(v_tick // 1000)}k" if v_tick >= 10000 else f"{v_tick:g}"
        bb = draw.textbbox((0, 0), lbl, font=ft)
        draw.text((cx0 - 12 - (bb[2] - bb[0]), gy - (bb[3] - bb[1]) / 2 - bb[1]), lbl, font=ft, fill=(148, 163, 184, 255))
        if 0 < i < 4:
            gx = cx0 + 12
            while gx < cx1 - 12:
                draw.line([(gx, gy), (min(gx + 10, cx1 - 12), gy)], fill=(226, 232, 240, 255), width=2)
                gx += 18

    # 阈值虚线
    a_ratio = _clamp((sensor.alarm_high - sensor.min_val) / span)
    if 0.05 < a_ratio < 0.98:
        ay = cy1 - (cy1 - cy0) * a_ratio
        gx = cx0 + 10
        while gx < cx1 - 10:
            draw.line([(gx, ay), (min(gx + 10, cx1 - 10), ay)], fill=(239, 68, 68, 150), width=2)
            gx += 18

    if len(history) < 2:
        _draw_centered_text(draw, (cx0 + cx1) / 2, (cy0 + cy1) / 2, "等待采集数据...", _get_font(22), (148, 163, 184, 255))
        return img.resize(size, Image.Resampling.LANCZOS)

    vals = list(history)
    px0, px1 = cx0 + 18, cx1 - 18
    py0, py1 = cy0 + 18, cy1 - 16
    pts = []
    n = len(vals)
    for i, v in enumerate(vals):
        r = _clamp((v - sensor.min_val) / span)
        pts.append((px0 + (px1 - px0) * i / max(1, n - 1), py1 - (py1 - py0) * r))

    # 真垂直渐变面积填充
    area_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(area_mask).polygon([(pts[0][0], cy1 - 2)] + pts + [(pts[-1][0], cy1 - 2)], fill=255)
    area_grad = _v_gradient((W, H), (*accent, 110), (*accent, 6))
    img = _composite_masked(img, area_grad, area_mask)

    draw = ImageDraw.Draw(img, "RGBA")
    draw.line(pts, fill=(*accent, 255), width=5, joint="curve")
    lx, ly = pts[-1]
    draw.ellipse((lx - 18, ly - 18, lx + 18, ly + 18), fill=(*_mix(accent, (255, 255, 255), 0.70), 255))
    draw.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), fill=(*accent, 255), outline=(255, 255, 255, 255), width=4)

    return img.resize(size, Image.Resampling.LANCZOS)


def render_detail_chart(
    sensor: SensorConfig,
    values: Sequence[float],
    size: Tuple[int, int],
) -> Image.Image:
    """子画面专用迷你趋势折线图（展示最近采集变化）。"""
    s = 2
    W, H = max(400, size[0] * s), max(120, size[1] * s)
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img, "RGBA")
    accent = _hex_rgb(sensor.color)

    cx0, cy0, cx1, cy1 = 76, 18, W - 20, H - 18
    draw.rounded_rectangle((cx0, cy0, cx1, cy1), radius=12, fill=(248, 250, 252, 255), outline=(226, 232, 240, 255), width=2)

    if len(values) < 2:
        _draw_centered_text(draw, (cx0 + cx1) / 2, (cy0 + cy1) / 2, "暂无足够趋势数据（采满 2 条后自动绘制）", _get_font(20), (148, 163, 184, 255))
        return img.resize(size, Image.Resampling.LANCZOS)

    lo = min(values)
    hi = max(values)
    pad = max(1.0, (hi - lo) * 0.2)
    y_min = lo - pad
    y_max = hi + pad
    span = max(1e-6, y_max - y_min)

    ft = _get_font(17)
    for i in range(3):
        frac = i / 2.0
        gy = cy1 - (cy1 - cy0) * frac
        lbl = f"{y_min + span * frac:.{min(1, sensor.decimals)}f}"
        bb = draw.textbbox((0, 0), lbl, font=ft)
        draw.text((cx0 - 10 - (bb[2] - bb[0]), gy - (bb[3] - bb[1]) / 2 - bb[1]), lbl, font=ft, fill=(148, 163, 184, 255))
        if i == 1:
            gx = cx0 + 10
            while gx < cx1 - 10:
                draw.line([(gx, gy), (min(gx + 10, cx1 - 10), gy)], fill=(226, 232, 240, 255), width=2)
                gx += 16

    px0, px1 = cx0 + 18, cx1 - 24
    py0, py1 = cy0 + 14, cy1 - 12
    n = len(values)
    pts = [(px0 + (px1 - px0) * i / max(1, n - 1), py1 - (py1 - py0) * _clamp((v - y_min) / span)) for i, v in enumerate(values)]

    area_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(area_mask).polygon([(pts[0][0], cy1 - 2)] + pts + [(pts[-1][0], cy1 - 2)], fill=255)
    area_grad = _v_gradient((W, H), (*accent, 90), (*accent, 6))
    img = _composite_masked(img, area_grad, area_mask)

    draw = ImageDraw.Draw(img, "RGBA")
    draw.line(pts, fill=(*accent, 255), width=4, joint="curve")
    lx, ly = pts[-1]
    draw.ellipse((lx - 14, ly - 14, lx + 14, ly + 14), fill=(*_mix(accent, (255, 255, 255), 0.68), 255))
    draw.ellipse((lx - 6, ly - 6, lx + 6, ly + 6), fill=(*accent, 255), outline=(255, 255, 255, 255), width=3)

    return img.resize(size, Image.Resampling.LANCZOS)


def render_sensor_visual(
    sensor: SensorConfig,
    value: Optional[float],
    ratio: float,
    phase: float,
    history: Sequence[float],
    size: Tuple[int, int],
    has_error: bool = False,
) -> Image.Image:
    style = sensor.widget_style
    if style == "wave_ball":
        return render_wave_ball(sensor, value, ratio, phase, size, has_error)
    if style == "tank_bar":
        return render_tank_bar(sensor, value, ratio, phase, size, has_error)
    if style == "arc_gauge":
        return render_arc_gauge(sensor, value, ratio, phase, size, has_error)
    return render_spark_chart(sensor, value, history, size, has_error)
