# -*- coding: utf-8 -*-
"""图1子画面（升级版）：深色主题顶栏 + 彩色左条统计卡 + 迷你实时趋势图 + 历史数据列表。"""
from __future__ import annotations

import csv
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List, Optional

from PIL import ImageTk

from .models import DATA_DIR, HistoryStore, ReadingRecord, SensorConfig
from .renderers import render_detail_chart


class SensorDetailDialog(tk.Toplevel):
    """传感器历史数据子画面（对应图1）。"""

    def __init__(
        self,
        master,
        sensor: SensorConfig,
        store: HistoryStore,
        port_name: str,
        on_close: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(master)
        self.sensor = sensor
        self.store = store
        self.port_name = port_name
        self._on_close = on_close
        self._all_records: List[ReadingRecord] = []
        self._chart_photo = None
        self._chart_size = (820, 128)

        self.title(f"{sensor.name} - 历史数据")
        self.geometry("900x720")
        self.minsize(740, 540)
        self.configure(bg="#EEF2F7")
        self.protocol("WM_DELETE_WINDOW", self._handle_close)

        self.var_filter = tk.StringVar()
        self.var_auto_top = tk.BooleanVar(value=True)
        self.var_filter.trace_add("write", lambda *_: self._render_table())

        self._build_ui()
        self.reload_history()

    def _build_ui(self) -> None:
        # ---- 深蓝主题顶栏（图1：该传感器的名字  地址  波特率）----
        banner = tk.Frame(self, bg="#0F172A")
        banner.pack(fill="x")
        b_inner = tk.Frame(banner, bg="#0F172A")
        b_inner.pack(fill="x", padx=22, pady=14)

        tk.Frame(b_inner, bg=self.sensor.color, width=6, height=44).pack(side="left", padx=(0, 12))

        name_col = tk.Frame(b_inner, bg="#0F172A")
        name_col.pack(side="left")
        tk.Label(name_col, text=self.sensor.name, font=("Microsoft YaHei UI", 16, "bold"), fg="#FFFFFF", bg="#0F172A").pack(anchor="w")
        tk.Label(name_col, text=f"寄存器：{self.sensor.effective_reg_desc()}", font=("Microsoft YaHei UI", 9), fg="#94A3B8", bg="#0F172A").pack(anchor="w", pady=(2, 0))

        pills = tk.Frame(b_inner, bg="#0F172A")
        pills.pack(side="right")
        self._make_dark_pill(pills, "串口", self.port_name or "模拟", "#FBBF24").pack(side="right", padx=5)
        self._make_dark_pill(pills, "波特率", f"{self.sensor.baud} bps", "#38BDF8").pack(side="right", padx=5)
        self._make_dark_pill(pills, "地址", f"0x{self.sensor.addr:02X} ({self.sensor.addr})", "#34D399").pack(side="right", padx=5)

        # 主题细彩线
        tk.Frame(self, bg=self.sensor.color, height=3).pack(fill="x")

        # ---- 统计信息卡片 ----
        stat_row = tk.Frame(self, bg="#EEF2F7")
        stat_row.pack(fill="x", padx=18, pady=(12, 8))
        self.lbl_latest = self._make_stat_card(stat_row, "最新值", "--", self.sensor.color)
        self.lbl_min = self._make_stat_card(stat_row, "最小值", "--", "#0284C7")
        self.lbl_max = self._make_stat_card(stat_row, "最大值", "--", "#D97706")
        self.lbl_avg = self._make_stat_card(stat_row, "平均值", "--", "#059669")
        self.lbl_cnt = self._make_stat_card(stat_row, "记录总数", "0 条", "#475569")

        # ---- 迷你实时趋势图 ----
        chart_card = tk.Frame(self, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1)
        chart_card.pack(fill="x", padx=18, pady=(0, 10))
        tk.Label(chart_card, text="实时变化趋势（最近 60 条）", font=("Microsoft YaHei UI", 9, "bold"), fg="#475569", bg="#FFFFFF").pack(anchor="w", padx=14, pady=(8, 0))
        self.chart_lbl = tk.Label(chart_card, bg="#FFFFFF", bd=0, height=128)
        self.chart_lbl.pack(fill="x", padx=8, pady=(2, 8))
        self.chart_lbl.bind("<Configure>", self._on_chart_resize)

        # ---- 历史列表工具栏 ----
        tool = tk.Frame(self, bg="#EEF2F7")
        tool.pack(fill="x", padx=18, pady=(0, 6))

        tk.Label(tool, text="历史数据列表", font=("Microsoft YaHei UI", 11, "bold"), fg="#0F172A", bg="#EEF2F7").pack(side="left")

        self._make_btn(tool, "清空历史", self._clear_history, "#FFFFFF", "#DC2626", "#FEE2E2").pack(side="right", padx=(6, 0))
        self._make_btn(tool, "导出 CSV", self._export_csv, "#0284C7", "#FFFFFF", "#0369A1").pack(side="right", padx=(8, 0))

        tk.Checkbutton(
            tool, text="置顶最新", variable=self.var_auto_top, command=self._render_table,
            font=("Microsoft YaHei UI", 9), bg="#EEF2F7", fg="#334155", activebackground="#EEF2F7",
        ).pack(side="right", padx=(8, 0))

        tk.Entry(tool, textvariable=self.var_filter, font=("Microsoft YaHei UI", 9), width=20, relief="solid", bd=1).pack(side="right", ipady=3, padx=(4, 0))
        tk.Label(tool, text="筛选：", font=("Microsoft YaHei UI", 9), fg="#64748B", bg="#EEF2F7").pack(side="right")

        # ---- 历史数据表格（严格三列：编号 | 时间 YYYY-MM-DD-HH-MM-SS | 数值）----
        table_wrap = tk.Frame(self, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1)
        table_wrap.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        cols = ("seq", "ts", "val")
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings", style="History.Treeview")
        self.tree.heading("seq", text="编号")
        self.tree.heading("ts", text="时间 YYYY-MM-DD-HH-MM-SS")
        self.tree.heading("val", text="数值")
        self.tree.column("seq", width=100, minwidth=80, anchor="center", stretch=False)
        self.tree.column("ts", width=300, minwidth=220, anchor="center", stretch=False)
        self.tree.column("val", width=380, minwidth=200, anchor="w", stretch=True)

        self.tree.tag_configure("odd", background="#F8FAFC")
        self.tree.tag_configure("even", background="#FFFFFF")
        self.tree.tag_configure("alarm", foreground="#DC2626")

        vsb = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # ---- 底部栏 ----
        bottom = tk.Frame(self, bg="#EEF2F7")
        bottom.pack(fill="x", padx=18, pady=(0, 12))
        tk.Label(
            bottom,
            text="每秒采集实时同步（列表展示最近 500 条，完整记录已持久化至 data/gui_history.db）。",
            font=("Microsoft YaHei UI", 8),
            fg="#64748B",
            bg="#EEF2F7",
        ).pack(side="left")
        self._make_btn(bottom, "关闭子画面", self._handle_close, "#FFFFFF", "#334155", "#E2E8F0").pack(side="right")

    def _make_dark_pill(self, parent, title: str, value: str, accent: str) -> tk.Frame:
        f = tk.Frame(parent, bg="#1E293B", highlightbackground="#334155", highlightthickness=1, padx=12, pady=5)
        tk.Label(f, text=title, font=("Microsoft YaHei UI", 8), fg="#94A3B8", bg="#1E293B").pack(anchor="w")
        tk.Label(f, text=value, font=("Segoe UI", 10, "bold"), fg=accent, bg="#1E293B").pack(anchor="w")
        return f

    def _make_stat_card(self, parent, title: str, value: str, color: str) -> tk.Label:
        wrap = tk.Frame(parent, bg="#FFFFFF", highlightbackground="#DCE3EC", highlightthickness=1)
        wrap.pack(side="left", fill="x", expand=True, padx=4)
        tk.Frame(wrap, bg=color, width=4).pack(side="left", fill="y")
        inner = tk.Frame(wrap, bg="#FFFFFF", padx=12, pady=8)
        inner.pack(side="left", fill="both", expand=True)
        tk.Label(inner, text=title, font=("Microsoft YaHei UI", 8), fg="#64748B", bg="#FFFFFF").pack(anchor="w")
        lbl = tk.Label(inner, text=value, font=("Segoe UI", 14, "bold"), fg=color, bg="#FFFFFF")
        lbl.pack(anchor="w", pady=(1, 0))
        return lbl

    def _make_btn(self, parent, text, cmd, bg, fg, hover) -> tk.Button:
        b = tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=hover,
            activeforeground=fg, relief="flat", bd=0, padx=14, pady=5,
            font=("Microsoft YaHei UI", 9, "bold"), cursor="hand2",
        )
        b.bind("<Enter>", lambda _e: b.config(bg=hover))
        b.bind("<Leave>", lambda _e: b.config(bg=bg))
        return b

    def _on_chart_resize(self, event) -> None:
        w = max(300, event.width - 4)
        if abs(w - self._chart_size[0]) > 10:
            self._chart_size = (w, 128)
            self._refresh_chart()

    def _refresh_chart(self) -> None:
        recent_vals = [r.value for r in reversed(self._all_records[:60])]
        im = render_detail_chart(self.sensor, recent_vals, self._chart_size)
        self._chart_photo = ImageTk.PhotoImage(im)
        self.chart_lbl.config(image=self._chart_photo)

    def _update_stats(self) -> None:
        st = self.store.stats(self.sensor.id)
        self.lbl_cnt.config(text=f"{st['count']} 条")
        unit = self.sensor.unit
        if self._all_records:
            self.lbl_latest.config(text=f"{self.sensor.format_value(self._all_records[0].value)} {unit}")
        else:
            self.lbl_latest.config(text="--")
        self.lbl_min.config(text=f"{self.sensor.format_value(st['min'])} {unit}" if st["min"] is not None else "--")
        self.lbl_max.config(text=f"{self.sensor.format_value(st['max'])} {unit}" if st["max"] is not None else "--")
        self.lbl_avg.config(text=f"{self.sensor.format_value(st['avg'])} {unit}" if st["avg"] is not None else "--")

    def reload_history(self) -> None:
        self._all_records = self.store.fetch_recent(self.sensor.id, limit=500)
        self._update_stats()
        self._refresh_chart()
        self._render_table()

    def append_record(self, rec: ReadingRecord) -> None:
        if rec.sensor_id != self.sensor.id:
            return
        self._all_records.insert(0, rec)
        if len(self._all_records) > 500:
            self._all_records = self._all_records[:500]
        self._update_stats()
        self._refresh_chart()

        kw = self.var_filter.get().strip().lower()
        if kw and kw not in rec.timestamp.lower() and kw not in rec.display.lower() and kw not in str(rec.seq):
            return

        tags = ["alarm"] if rec.value >= self.sensor.alarm_high else []
        idx = 0 if self.var_auto_top.get() else "end"
        tags.append("even" if rec.seq % 2 == 0 else "odd")
        self.tree.insert("", idx, values=(rec.seq, rec.timestamp, rec.display), tags=tuple(tags))
        children = self.tree.get_children()
        if len(children) > 500:
            self.tree.delete(children[-1] if self.var_auto_top.get() else children[0])
        if not self.var_auto_top.get() and children:
            self.tree.see(children[-1])

    def _render_table(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        kw = self.var_filter.get().strip().lower()
        rows = self._all_records if self.var_auto_top.get() else list(reversed(self._all_records))
        if kw:
            rows = [r for r in rows if kw in r.timestamp.lower() or kw in r.display.lower() or kw in str(r.seq)]
        for rec in rows:
            tags = ["alarm"] if rec.value >= self.sensor.alarm_high else []
            tags.append("even" if rec.seq % 2 == 0 else "odd")
            self.tree.insert("", "end", values=(rec.seq, rec.timestamp, rec.display), tags=tuple(tags))

    def _export_csv(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self, title="导出历史数据", initialdir=DATA_DIR,
            initialfile=f"{self.sensor.name}_历史数据.csv",
            defaultextension=".csv", filetypes=[("CSV 文件", "*.csv")],
        )
        if not path:
            return
        try:
            records = self.store.fetch_recent(self.sensor.id, limit=50000)
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["编号", "时间 YYYY-MM-DD-HH-MM-SS", "数值", "传感器", "地址", "波特率"])
                for r in reversed(records):
                    w.writerow([r.seq, r.timestamp, r.display, self.sensor.name, f"0x{self.sensor.addr:02X}", self.sensor.baud])
            messagebox.showinfo("导出成功", f"已导出 {len(records)} 条记录到：\n{path}", parent=self)
        except Exception as e:
            messagebox.showerror("导出失败", str(e), parent=self)

    def _clear_history(self) -> None:
        if messagebox.askyesno("确认清空", f"确定清空【{self.sensor.name}】的全部历史数据吗？", parent=self):
            self.store.clear_sensor(self.sensor.id)
            self.reload_history()

    def _handle_close(self) -> None:
        if self._on_close:
            self._on_close(self.sensor.id)
        self.destroy()
