# -*- coding: utf-8 -*-
"""图2主画面（升级版现代工业仪表盘）：深蓝品牌顶栏 + 精炼控制条 + 2×2 顶部彩条仪表卡片。"""
from __future__ import annotations

import math
import queue
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk
from typing import Callable, Deque, Dict, Optional

from PIL import ImageTk

from .collector import HAS_SERIAL, CollectorWorker, list_serial_ports
from .config_dialog import SensorConfigDialog
from .detail_dialog import SensorDetailDialog
from .models import (
    BAUD_RATES,
    DATA_DIR,
    AppConfig,
    HistoryStore,
    ReadingRecord,
    SensorConfig,
    load_config,
    save_config,
)
from .renderers import make_logo_image, render_sensor_visual


class SensorCard(tk.Frame):
    """现代传感器卡片：顶部主题彩条 + 状态灯 + 地址/波特率徽章 + 2x 超采样仪表 + 点击进子画面。"""

    def __init__(self, master, sensor: SensorConfig, on_click: Callable[[str], None]):
        super().__init__(
            master,
            bg="#FFFFFF",
            highlightbackground="#DCE3EC",
            highlightthickness=1,
            cursor="hand2",
        )
        self.sensor = sensor
        self.on_click = on_click
        self.value: Optional[float] = None
        self.display_ratio: float = 0.0
        self.target_ratio: float = 0.0
        self.phase: float = 0.0
        self.history: Deque[float] = deque(maxlen=40)
        self.has_error: bool = False
        self._photo = None
        self._last_size = (480, 220)
        self._dirty = True

        # 顶部 4px 主题色条
        self.accent_bar = tk.Frame(self, bg=sensor.color, height=4)
        self.accent_bar.pack(fill="x", side="top")

        # 标题行
        hdr = tk.Frame(self, bg="#FFFFFF")
        hdr.pack(fill="x", padx=18, pady=(12, 2))

        self.dot = tk.Label(hdr, text="●", font=("Microsoft YaHei UI", 10), fg="#94A3B8", bg="#FFFFFF")
        self.dot.pack(side="left", padx=(0, 7))

        self.lbl_title = tk.Label(hdr, text=sensor.name, font=("Microsoft YaHei UI", 12, "bold"), fg="#0F172A", bg="#FFFFFF")
        self.lbl_title.pack(side="left")

        self.lbl_meta = tk.Label(
            hdr,
            text=f"0x{sensor.addr:02X}  ·  {sensor.baud} bps",
            font=("Segoe UI", 9, "bold"),
            fg="#334155",
            bg="#F1F5F9",
            padx=9,
            pady=2,
        )
        self.lbl_meta.pack(side="right")

        # 中央仪表图像区
        self.img_label = tk.Label(self, bg="#FFFFFF", bd=0)
        self.img_label.pack(fill="both", expand=True, padx=10, pady=2)
        self.img_label.bind("<Configure>", self._on_resize)

        # 底部细分隔线 + 信息栏
        tk.Frame(self, bg="#EEF2F6", height=1).pack(fill="x", padx=18)

        ftr = tk.Frame(self, bg="#FFFFFF")
        ftr.pack(fill="x", padx=18, pady=(8, 11))

        self.lbl_sub = tk.Label(ftr, text="点击卡片查看历史数据列表", font=("Microsoft YaHei UI", 9), fg="#64748B", bg="#FFFFFF")
        self.lbl_sub.pack(side="left")

        self.lbl_hint = tk.Label(ftr, text="历史详情 ›", font=("Microsoft YaHei UI", 9, "bold"), fg=sensor.color, bg="#FFFFFF")
        self.lbl_hint.pack(side="right")

        self.lbl_time = tk.Label(ftr, text="等待数据", font=("Segoe UI", 9), fg="#94A3B8", bg="#FFFFFF")
        self.lbl_time.pack(side="right", padx=(0, 12))

        self._bind_tree(self)

    def _bind_tree(self, widget) -> None:
        widget.bind("<ButtonRelease-1>", lambda _e: self.on_click(self.sensor.id), add="+")
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        for child in widget.winfo_children():
            self._bind_tree(child)

    def _on_enter(self, _e=None) -> None:
        self.config(highlightbackground=self.sensor.color, highlightthickness=2)

    def _on_leave(self, _e=None) -> None:
        self.config(highlightbackground="#DCE3EC", highlightthickness=1)

    def _on_resize(self, event) -> None:
        w, h = max(220, event.width - 4), max(150, event.height - 4)
        if abs(w - self._last_size[0]) > 4 or abs(h - self._last_size[1]) > 4:
            self._last_size = (w, h)
            self._dirty = True

    def update_reading(self, value: float, extras: dict, timestamp: str) -> None:
        self.value = value
        self.has_error = False
        self.history.append(value)
        span = self.sensor.max_val - self.sensor.min_val
        self.target_ratio = 0.0 if span <= 0 else max(0.0, min(1.0, (value - self.sensor.min_val) / span))
        is_alarm = value >= self.sensor.alarm_high
        self.dot.config(fg="#EF4444" if is_alarm else "#10B981")
        self.accent_bar.config(bg="#EF4444" if is_alarm else self.sensor.color)

        sub = self.sensor.format_subtitle(extras)
        if sub:
            self.lbl_sub.config(text=sub, fg="#1E293B", font=("Microsoft YaHei UI", 9, "bold"))
        else:
            state_txt = "超过告警阈值" if is_alarm else f"量程 {self.sensor.min_val:g} ~ {self.sensor.max_val:g} {self.sensor.unit}"
            self.lbl_sub.config(text=state_txt, fg="#DC2626" if is_alarm else "#64748B", font=("Microsoft YaHei UI", 9, "bold" if is_alarm else "normal"))
        self.lbl_time.config(text=timestamp[-8:].replace("-", ":"))
        self._dirty = True

    def update_error(self, message: str) -> None:
        self.has_error = True
        self.dot.config(fg="#EF4444")
        self.accent_bar.config(bg="#94A3B8")
        self.lbl_sub.config(text=f"读取异常：{message}", fg="#DC2626", font=("Microsoft YaHei UI", 9))
        self._dirty = True

    def render_frame(self, force: bool = False) -> None:
        is_animated = self.sensor.widget_style in ("wave_ball", "tank_bar")
        diff = self.target_ratio - self.display_ratio
        moving = abs(diff) > 0.002
        if moving:
            self.display_ratio += diff * 0.22
        else:
            self.display_ratio = self.target_ratio

        if is_animated:
            self.phase = (self.phase + 0.22) % (math.tau * 100)

        if not (force or self._dirty or moving or is_animated):
            return

        self._dirty = False
        img = render_sensor_visual(
            sensor=self.sensor,
            value=self.value,
            ratio=self.display_ratio,
            phase=self.phase,
            history=list(self.history),
            size=self._last_size,
            has_error=self.has_error,
        )
        self._photo = ImageTk.PhotoImage(img)
        self.img_label.config(image=self._photo)


class MainWindow(tk.Tk):
    """RS485 多传感器实时监控平台主画面（对应图2）。"""

    def __init__(self, auto_start: bool = False, store: Optional[HistoryStore] = None):
        super().__init__()
        self.cfg: AppConfig = load_config()
        self.store = store if store is not None else HistoryStore()
        self.worker: Optional[CollectorWorker] = None
        self.cards: Dict[str, SensorCard] = {}
        self.detail_dialogs: Dict[str, SensorDetailDialog] = {}
        self._ui_queue: "queue.Queue[tuple]" = queue.Queue()
        self._port_map: Dict[str, str] = {}
        self._closed = False

        self.title("RS485 多传感器实时监控平台")
        self.geometry("1160x800")
        self.minsize(920, 640)
        self.configure(bg="#EEF2F7")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # 应用窗口图标
        try:
            self._icon_img = ImageTk.PhotoImage(make_logo_image(48))
            self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        self._setup_styles()
        self._build_ui()
        self._refresh_ports()
        self._rebuild_cards()
        self._preload_latest()

        self._poll_queue()
        self._anim_tick()

        if auto_start:
            self.after(250, self._start_collect)

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "History.Treeview",
            font=("Microsoft YaHei UI", 10),
            rowheight=36,
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground="#0F172A",
            borderwidth=0,
        )
        style.configure(
            "History.Treeview.Heading",
            font=("Microsoft YaHei UI", 10, "bold"),
            background="#F1F5F9",
            foreground="#334155",
            relief="flat",
            padding=(10, 10),
        )
        style.map(
            "History.Treeview",
            background=[("selected", "#E0F2FE")],
            foreground=[("selected", "#0C4A6E")],
        )
        style.configure("TCombobox", padding=4, fieldbackground="#FFFFFF")

    def _build_ui(self) -> None:
        # ---- 深蓝现代品牌顶栏（整合图2核心三要素：COM口编号 / 传感器数量 / 波特率）----
        banner = tk.Frame(self, bg="#0F172A")
        banner.pack(fill="x", side="top")

        b_inner = tk.Frame(banner, bg="#0F172A")
        b_inner.pack(fill="x", padx=22, pady=14)

        # 左侧 Logo + 标题
        self._logo_photo = ImageTk.PhotoImage(make_logo_image(40))
        tk.Label(b_inner, image=self._logo_photo, bg="#0F172A", bd=0).pack(side="left", padx=(0, 12))

        title_col = tk.Frame(b_inner, bg="#0F172A")
        title_col.pack(side="left")
        tk.Label(title_col, text="RS485 多传感器实时监控平台", font=("Microsoft YaHei UI", 15, "bold"), fg="#FFFFFF", bg="#0F172A").pack(anchor="w")
        tk.Label(title_col, text="Modbus-RTU  ·  Real-Time Telemetry Dashboard", font=("Segoe UI", 8), fg="#94A3B8", bg="#0F172A").pack(anchor="w")

        # 右侧启停按钮
        self.btn_toggle = tk.Button(
            b_inner,
            text="▶  开始采集",
            font=("Microsoft YaHei UI", 10, "bold"),
            bg="#0EA5E9",
            fg="#FFFFFF",
            activebackground="#0284C7",
            activeforeground="#FFFFFF",
            relief="flat",
            padx=22,
            pady=8,
            cursor="hand2",
            command=self._toggle_collect,
        )
        self.btn_toggle.pack(side="right", padx=(14, 0))
        self.btn_toggle.bind("<Enter>", lambda _e: self.btn_toggle.config(bg="#DC2626" if (self.worker and self.worker.is_alive()) else "#0284C7"))
        self.btn_toggle.bind("<Leave>", lambda _e: self.btn_toggle.config(bg="#EF4444" if (self.worker and self.worker.is_alive()) else "#0EA5E9"))

        # 右中：三大核心信息深色磨砂胶囊（COM口编号 / 传感器数量 / 波特率）
        pills = tk.Frame(b_inner, bg="#0F172A")
        pills.pack(side="right")

        self.lbl_baud_pill = self._make_dark_pill(pills, "波特率", f"{self.cfg.baud} bps", "#38BDF8")
        self.lbl_baud_pill.master.pack(side="right", padx=6)

        self.lbl_count_pill = self._make_dark_pill(pills, "传感器数量", "4 台", "#34D399")
        self.lbl_count_pill.master.pack(side="right", padx=6)

        self.lbl_com_pill = self._make_dark_pill(pills, "COM口编号", self.cfg.port, "#FBBF24")
        self.lbl_com_pill.master.pack(side="right", padx=6)

        # ---- 底部细彩渐变边线 ----
        tk.Frame(self, bg="#0EA5E9", height=2).pack(fill="x", side="top")

        # ---- 白色精炼控制工具条 ----
        ctrl = tk.Frame(self, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        ctrl.pack(fill="x", padx=20, pady=(14, 8))

        c_row = tk.Frame(ctrl, bg="#FFFFFF")
        c_row.pack(fill="x", padx=16, pady=10)

        tk.Label(c_row, text="COM口", font=("Microsoft YaHei UI", 9, "bold"), fg="#475569", bg="#FFFFFF").pack(side="left", padx=(0, 6))
        self.v_port = tk.StringVar()
        self.cb_port = ttk.Combobox(c_row, textvariable=self.v_port, state="readonly", width=18)
        self.cb_port.pack(side="left")
        self.cb_port.bind("<<ComboboxSelected>>", lambda _e: self._save_prefs())

        self._make_flat_btn(c_row, "刷新", self._refresh_ports, bg="#F1F5F9", fg="#334155", hover="#E2E8F0", padx=10, pady=3).pack(side="left", padx=(6, 14))

        tk.Label(c_row, text="波特率", font=("Microsoft YaHei UI", 9, "bold"), fg="#475569", bg="#FFFFFF").pack(side="left", padx=(0, 6))
        self.v_baud = tk.StringVar(value=f"{self.cfg.baud} bps")
        self.cb_baud = ttk.Combobox(c_row, textvariable=self.v_baud, values=[f"{b} bps" for b in BAUD_RATES], state="readonly", width=10)
        self.cb_baud.pack(side="left", padx=(0, 14))
        self.cb_baud.bind("<<ComboboxSelected>>", lambda _e: self._save_prefs())

        tk.Label(c_row, text="数据源", font=("Microsoft YaHei UI", 9, "bold"), fg="#475569", bg="#FFFFFF").pack(side="left", padx=(0, 6))
        self.v_mode = tk.StringVar(value="模拟数据（演示）" if self.cfg.sim_mode else "真实串口（RS485）")
        self.cb_mode = ttk.Combobox(c_row, textvariable=self.v_mode, values=["模拟数据（演示）", "真实串口（RS485）"], state="readonly", width=16)
        self.cb_mode.pack(side="left", padx=(0, 14))
        self.cb_mode.bind("<<ComboboxSelected>>", lambda _e: self._save_prefs())

        tk.Label(c_row, text="间隔(s)", font=("Microsoft YaHei UI", 9, "bold"), fg="#475569", bg="#FFFFFF").pack(side="left", padx=(0, 6))
        self.v_interval = tk.StringVar(value=f"{self.cfg.interval:.1f}")
        self.sp_interval = tk.Spinbox(c_row, from_=0.5, to=60.0, increment=0.5, textvariable=self.v_interval, width=5, relief="solid", bd=1, command=self._save_prefs)
        self.sp_interval.pack(side="left", ipady=2, padx=(0, 12))

        self.v_csv = tk.BooleanVar(value=self.cfg.save_csv)
        self.chk_csv = tk.Checkbutton(c_row, text="写CSV", variable=self.v_csv, command=self._save_prefs, bg="#FFFFFF", fg="#334155", activebackground="#FFFFFF", font=("Microsoft YaHei UI", 9))
        self.chk_csv.pack(side="left", padx=(0, 10))

        self.btn_cfg = self._make_flat_btn(c_row, "⚙ 传感器配置", self._open_config, bg="#E0F2FE", fg="#0369A1", hover="#BAE6FD", padx=12, pady=3)
        self.btn_cfg.pack(side="left")

        self.lbl_state = tk.Label(c_row, text="待机中 · 点击卡片看历史", font=("Microsoft YaHei UI", 9), fg="#64748B", bg="#FFFFFF")
        self.lbl_state.pack(side="right")
        self.state_dot = tk.Label(c_row, text="●", font=("Microsoft YaHei UI", 10), fg="#94A3B8", bg="#FFFFFF")
        self.state_dot.pack(side="right", padx=(0, 5))

        # ---- 中央 2×2 卡片网格（对应图2四个框）----
        self.grid_frame = tk.Frame(self, bg="#EEF2F7")
        self.grid_frame.pack(fill="both", expand=True, padx=14, pady=(2, 10))

        # ---- 底部状态栏 ----
        status = tk.Frame(self, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        status.pack(fill="x", side="bottom")
        tk.Label(status, text=f"数据库：{DATA_DIR}\\gui_history.db", font=("Microsoft YaHei UI", 8), fg="#64748B", bg="#FFFFFF", padx=18, pady=5).pack(side="left")
        self.lbl_total = tk.Label(status, text=f"累计记录：{self.store.total_count()} 条", font=("Microsoft YaHei UI", 8, "bold"), fg="#0F172A", bg="#FFFFFF", padx=18, pady=5)
        self.lbl_total.pack(side="right")

    def _make_dark_pill(self, parent, title: str, value: str, accent: str) -> tk.Label:
        f = tk.Frame(parent, bg="#1E293B", highlightbackground="#334155", highlightthickness=1, padx=13, pady=5)
        tk.Label(f, text=title, font=("Microsoft YaHei UI", 8), fg="#94A3B8", bg="#1E293B").pack(anchor="w")
        lbl = tk.Label(f, text=value, font=("Segoe UI", 11, "bold"), fg=accent, bg="#1E293B")
        lbl.pack(anchor="w")
        return lbl

    def _make_flat_btn(self, parent, text, cmd, bg="#F1F5F9", fg="#0F172A", hover="#E2E8F0", padx=12, pady=4) -> tk.Button:
        b = tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=hover,
            activeforeground=fg, relief="flat", bd=0, padx=padx, pady=pady,
            font=("Microsoft YaHei UI", 9, "bold"), cursor="hand2",
        )
        b.bind("<Enter>", lambda _e: b.config(bg=hover) if str(b["state"]) == "normal" else None)
        b.bind("<Leave>", lambda _e: b.config(bg=bg) if str(b["state"]) == "normal" else None)
        return b

    def _current_port(self) -> str:
        sel = self.v_port.get()
        if sel in self._port_map:
            return self._port_map[sel]
        return sel.split(" ")[0].strip() if sel else "COM3"

    def _current_baud(self) -> int:
        try:
            return int(self.v_baud.get().replace("bps", "").strip())
        except Exception:
            return 4800

    def _update_header_pills(self) -> None:
        self.lbl_com_pill.config(text=self._current_port())
        self.lbl_baud_pill.config(text=f"{self._current_baud()} bps")
        enabled = len([s for s in self.cfg.sensors if s.enabled])
        self.lbl_count_pill.config(text=f"{enabled} 台")

    def _refresh_ports(self) -> None:
        ports = list_serial_ports()
        self._port_map.clear()
        labels = []
        if ports:
            for dev, desc in ports:
                self._port_map[desc] = dev
                labels.append(desc)
        else:
            lbl = "COM3 (未检测到)"
            self._port_map[lbl] = "COM3"
            labels.append(lbl)
        self.cb_port["values"] = labels

        chosen = labels[0]
        for lbl, dev in self._port_map.items():
            if dev == self.cfg.port:
                chosen = lbl
                break
        self.v_port.set(chosen)
        self._update_header_pills()

    def _save_prefs(self) -> None:
        self.cfg.port = self._current_port()
        self.cfg.baud = self._current_baud()
        self.cfg.sim_mode = self.v_mode.get().startswith("模拟")
        try:
            self.cfg.interval = max(0.5, min(60.0, float(self.v_interval.get())))
        except Exception:
            self.cfg.interval = 1.0
        self.cfg.save_csv = bool(self.v_csv.get())
        self._update_header_pills()
        save_config(self.cfg)

    def _rebuild_cards(self) -> None:
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.cards.clear()

        enabled = [s for s in self.cfg.sensors if s.enabled]
        self._update_header_pills()

        cols = 2
        for c in range(cols):
            self.grid_frame.columnconfigure(c, weight=1, uniform="col")
        rows = max(1, (len(enabled) + cols - 1) // cols)
        for r in range(rows):
            self.grid_frame.rowconfigure(r, weight=1, uniform="row")

        for i, s in enumerate(enabled):
            card = SensorCard(self.grid_frame, s, on_click=self._open_detail)
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=8, pady=8)
            self.cards[s.id] = card

    def _preload_latest(self) -> None:
        for s in self.cfg.sensors:
            if not s.enabled or s.id not in self.cards:
                continue
            recent = self.store.fetch_recent(s.id, limit=30)
            if not recent:
                continue
            card = self.cards[s.id]
            for rec in reversed(recent):
                card.history.append(rec.value)
            latest = recent[0]
            card.update_reading(latest.value, latest.extras, latest.timestamp)
            card.display_ratio = card.target_ratio
            card.render_frame(force=True)

    def _toggle_collect(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            self._stop_collect()
        else:
            self._start_collect()

    def _start_collect(self) -> None:
        self._save_prefs()
        enabled = [s for s in self.cfg.sensors if s.enabled]
        if not enabled:
            messagebox.showwarning("提示", "请至少启用 1 台传感器", parent=self)
            return
        if not self.cfg.sim_mode and not HAS_SERIAL:
            messagebox.showwarning("缺少依赖", "当前环境未安装 pyserial，无法连接真实串口。", parent=self)
            return

        self.worker = CollectorWorker(
            store=self.store,
            port=self.cfg.port,
            default_baud=self.cfg.baud,
            interval=self.cfg.interval,
            sim_mode=self.cfg.sim_mode,
            sensors=enabled,
            save_csv=self.cfg.save_csv,
            on_reading=lambda rec: self._ui_queue.put(("reading", rec)),
            on_error=lambda sid, msg: self._ui_queue.put(("error", sid, msg)),
            on_status=lambda msg, ok: self._ui_queue.put(("status", msg, ok)),
            on_cycle=lambda total: self._ui_queue.put(("cycle", total)),
            on_finished=lambda: self._ui_queue.put(("finished",)),
        )
        self.worker.start()

        self.btn_toggle.config(text="■  停止采集", bg="#EF4444", activebackground="#DC2626")
        self.cb_port.config(state="disabled")
        self.cb_baud.config(state="disabled")
        self.cb_mode.config(state="disabled")
        self.sp_interval.config(state="disabled")
        self.chk_csv.config(state="disabled")
        self.btn_cfg.config(state="disabled")

    def _stop_collect(self) -> None:
        if self.worker is not None:
            self.worker.stop()

    def _poll_queue(self) -> None:
        if self._closed:
            return
        try:
            while True:
                item = self._ui_queue.get_nowait()
                kind = item[0]
                if kind == "reading":
                    rec: ReadingRecord = item[1]
                    card = self.cards.get(rec.sensor_id)
                    if card:
                        card.update_reading(rec.value, rec.extras, rec.timestamp)
                    dlg = self.detail_dialogs.get(rec.sensor_id)
                    if dlg and dlg.winfo_exists():
                        dlg.append_record(rec)
                elif kind == "error":
                    _, sid, msg = item
                    card = self.cards.get(sid)
                    if card:
                        card.update_error(msg)
                elif kind == "status":
                    _, msg, ok = item
                    col = "#10B981" if ok else "#94A3B8"
                    if "失败" in msg:
                        col = "#EF4444"
                    self.state_dot.config(fg=col)
                    self.lbl_state.config(text=msg)
                elif kind == "cycle":
                    self.lbl_total.config(text=f"累计记录：{item[1]} 条")
                elif kind == "finished":
                    self.worker = None
                    self.btn_toggle.config(text="▶  开始采集", bg="#0EA5E9", activebackground="#0284C7")
                    self.cb_port.config(state="readonly")
                    self.cb_baud.config(state="readonly")
                    self.cb_mode.config(state="readonly")
                    self.sp_interval.config(state="normal")
                    self.chk_csv.config(state="normal")
                    self.btn_cfg.config(state="normal")
        except queue.Empty:
            pass
        self.after(60, self._poll_queue)

    def _anim_tick(self) -> None:
        if self._closed:
            return
        for card in self.cards.values():
            card.render_frame()
        self.after(80, self._anim_tick)

    def _open_detail(self, sensor_id: str) -> None:
        sensor = next((s for s in self.cfg.sensors if s.id == sensor_id), None)
        if sensor is None:
            return
        dlg = self.detail_dialogs.get(sensor_id)
        if dlg is not None and dlg.winfo_exists():
            dlg.lift()
            dlg.focus_force()
            return
        port_label = "模拟" if self.cfg.sim_mode else self.cfg.port
        dlg = SensorDetailDialog(
            self,
            sensor=sensor,
            store=self.store,
            port_name=port_label,
            on_close=lambda sid: self.detail_dialogs.pop(sid, None),
        )
        self.detail_dialogs[sensor_id] = dlg

    def _open_config(self) -> None:
        dlg = SensorConfigDialog(self, self.cfg.sensors)
        self.wait_window(dlg)
        if dlg.result is not None:
            self.cfg.sensors = dlg.result
            save_config(self.cfg)
            for d in list(self.detail_dialogs.values()):
                if d.winfo_exists():
                    d.destroy()
            self.detail_dialogs.clear()
            self._rebuild_cards()
            self._preload_latest()

    def _on_close(self) -> None:
        self._closed = True
        if self.worker is not None:
            self.worker.stop()
            self.worker.join(timeout=1.5)
        for d in list(self.detail_dialogs.values()):
            if d.winfo_exists():
                d.destroy()
        self.destroy()
