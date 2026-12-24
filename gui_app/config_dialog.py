# -*- coding: utf-8 -*-
"""传感器配置弹窗（Tkinter）：支持增删改名称、地址、波特率、传感器类型、显示样式与自定义寄存器。"""
from __future__ import annotations

import copy
import tkinter as tk
import uuid
from tkinter import messagebox, ttk
from typing import List, Optional

from .models import (
    BAUD_RATES,
    DEFAULT_COLORS,
    SENSOR_TYPE_SPECS,
    WIDGET_STYLE_LABELS,
    SensorConfig,
)


class _SensorEditDialog(tk.Toplevel):
    def __init__(self, master, sensor: SensorConfig):
        super().__init__(master)
        self.sensor = copy.deepcopy(sensor)
        self.result: Optional[SensorConfig] = None

        self.title("编辑传感器参数")
        self.geometry("460x530")
        self.resizable(False, False)
        self.configure(bg="#F8FAFC")
        self.transient(master)
        self.grab_set()

        self.type_keys = list(SENSOR_TYPE_SPECS.keys())
        self.type_labels = [SENSOR_TYPE_SPECS[k]["label"] for k in self.type_keys]
        self.widget_keys = list(WIDGET_STYLE_LABELS.keys())
        self.widget_labels = [WIDGET_STYLE_LABELS[k] for k in self.widget_keys]

        frm = tk.Frame(self, bg="#F8FAFC", padx=22, pady=16)
        frm.pack(fill="both", expand=True)

        self.v_name = tk.StringVar(value=self.sensor.name)
        self.v_addr = tk.IntVar(value=self.sensor.addr)
        self.v_baud = tk.StringVar(value=str(self.sensor.baud))
        self.v_type = tk.StringVar(value=SENSOR_TYPE_SPECS.get(self.sensor.sensor_type, SENSOR_TYPE_SPECS["custom"])["label"])
        self.v_widget = tk.StringVar(value=WIDGET_STYLE_LABELS.get(self.sensor.widget_style, self.widget_labels[0]))
        self.v_unit = tk.StringVar(value=self.sensor.unit)
        self.v_min = tk.StringVar(value=str(self.sensor.min_val))
        self.v_max = tk.StringVar(value=str(self.sensor.max_val))
        self.v_alarm = tk.StringVar(value=str(self.sensor.alarm_high))
        self.v_dec = tk.IntVar(value=self.sensor.decimals)
        self.v_reg = tk.StringVar(value=f"0x{self.sensor.effective_start_reg():04X}")
        self.v_scale = tk.StringVar(value=str(self.sensor.scale if self.sensor.scale is not None else 1.0))
        self.v_signed = tk.BooleanVar(value=self.sensor.signed)
        self.v_enabled = tk.BooleanVar(value=self.sensor.enabled)

        rows = [
            ("传感器名称：", tk.Entry(frm, textvariable=self.v_name, width=26)),
            ("Modbus 地址：", tk.Spinbox(frm, from_=1, to=247, textvariable=self.v_addr, width=24)),
            ("波特率 (bps)：", ttk.Combobox(frm, textvariable=self.v_baud, values=[str(b) for b in BAUD_RATES], state="readonly", width=23)),
            ("传感器类型：", ttk.Combobox(frm, textvariable=self.v_type, values=self.type_labels, state="readonly", width=23)),
            ("主画面样式：", ttk.Combobox(frm, textvariable=self.v_widget, values=self.widget_labels, state="readonly", width=23)),
            ("数值单位：", tk.Entry(frm, textvariable=self.v_unit, width=26)),
            ("量程下限：", tk.Entry(frm, textvariable=self.v_min, width=26)),
            ("量程上限：", tk.Entry(frm, textvariable=self.v_max, width=26)),
            ("告警阈值：", tk.Entry(frm, textvariable=self.v_alarm, width=26)),
            ("小数位数：", tk.Spinbox(frm, from_=0, to=3, textvariable=self.v_dec, width=24)),
        ]
        for i, (label, w) in enumerate(rows):
            tk.Label(frm, text=label, bg="#F8FAFC", fg="#334155", font=("Microsoft YaHei UI", 9, "bold")).grid(row=i, column=0, sticky="e", pady=5, padx=(0, 8))
            w.grid(row=i, column=1, sticky="w", pady=5)
            if i == 3:
                w.bind("<<ComboboxSelected>>", self._on_type_changed)

        self.ent_reg = tk.Entry(frm, textvariable=self.v_reg, width=26)
        self.ent_scale = tk.Entry(frm, textvariable=self.v_scale, width=26)
        tk.Label(frm, text="起始寄存器(自定义)：", bg="#F8FAFC", fg="#64748B", font=("Microsoft YaHei UI", 9)).grid(row=10, column=0, sticky="e", pady=5, padx=(0, 8))
        self.ent_reg.grid(row=10, column=1, sticky="w", pady=5)
        tk.Label(frm, text="倍率(自定义)：", bg="#F8FAFC", fg="#64748B", font=("Microsoft YaHei UI", 9)).grid(row=11, column=0, sticky="e", pady=5, padx=(0, 8))
        self.ent_scale.grid(row=11, column=1, sticky="w", pady=5)

        self.chk_signed = tk.Checkbutton(frm, text="有符号整数（如负温度）", variable=self.v_signed, bg="#F8FAFC")
        self.chk_signed.grid(row=12, column=1, sticky="w", pady=2)
        tk.Checkbutton(frm, text="启用该传感器采集", variable=self.v_enabled, bg="#F8FAFC").grid(row=13, column=1, sticky="w", pady=2)

        btns = tk.Frame(self, bg="#F8FAFC", padx=22, pady=12)
        btns.pack(fill="x")
        tk.Button(btns, text="保存", bg="#0284C7", fg="#FFFFFF", font=("Microsoft YaHei UI", 9, "bold"), relief="flat", padx=18, pady=5, cursor="hand2", command=self._save).pack(side="right", padx=(8, 0))
        tk.Button(btns, text="取消", bg="#FFFFFF", fg="#334155", font=("Microsoft YaHei UI", 9), relief="solid", bd=1, padx=16, pady=5, cursor="hand2", command=self.destroy).pack(side="right")

        self._toggle_custom()

    def _current_type_key(self) -> str:
        lbl = self.v_type.get()
        for k, spec in SENSOR_TYPE_SPECS.items():
            if spec["label"] == lbl:
                return k
        return "custom"

    def _current_widget_key(self) -> str:
        lbl = self.v_widget.get()
        for k, text in WIDGET_STYLE_LABELS.items():
            if text == lbl:
                return k
        return "wave_ball"

    def _on_type_changed(self, _e=None) -> None:
        key = self._current_type_key()
        spec = SENSOR_TYPE_SPECS.get(key)
        if spec:
            self.v_unit.set(spec["unit"])
            self.v_min.set(str(spec["min_val"]))
            self.v_max.set(str(spec["max_val"]))
            self.v_alarm.set(str(spec["alarm_high"]))
            self.v_dec.set(spec["decimals"])
            self.v_reg.set(f"0x{spec['start_reg']:04X}")
        self._toggle_custom()

    def _toggle_custom(self) -> None:
        st = "normal" if self._current_type_key() == "custom" else "disabled"
        self.ent_reg.config(state=st)
        self.ent_scale.config(state=st)
        self.chk_signed.config(state=st)

    def _save(self) -> None:
        name = self.v_name.get().strip()
        if not name:
            messagebox.showwarning("提示", "传感器名称不能为空", parent=self)
            return
        try:
            mn = float(self.v_min.get())
            mx = float(self.v_max.get())
            alarm = float(self.v_alarm.get())
            if mx <= mn:
                raise ValueError("量程上限必须大于下限")
            addr = int(self.v_addr.get())
            baud = int(self.v_baud.get())
            dec = int(self.v_dec.get())
        except Exception as e:
            messagebox.showwarning("参数有误", str(e), parent=self)
            return

        stype = self._current_type_key()
        self.sensor.name = name
        self.sensor.addr = addr
        self.sensor.baud = baud
        self.sensor.sensor_type = stype
        self.sensor.widget_style = self._current_widget_key()
        self.sensor.unit = self.v_unit.get().strip()
        self.sensor.min_val = mn
        self.sensor.max_val = mx
        self.sensor.alarm_high = alarm
        self.sensor.decimals = dec
        self.sensor.enabled = self.v_enabled.get()
        if stype == "custom":
            try:
                self.sensor.start_reg = int(self.v_reg.get().strip(), 0)
                self.sensor.reg_count = 1
                self.sensor.scale = float(self.v_scale.get().strip())
                self.sensor.signed = self.v_signed.get()
            except Exception as e:
                messagebox.showwarning("自定义参数有误", str(e), parent=self)
                return
        else:
            self.sensor.start_reg = None
            self.sensor.reg_count = None
            self.sensor.scale = None
            self.sensor.signed = False

        self.result = self.sensor
        self.destroy()


class SensorConfigDialog(tk.Toplevel):
    """传感器列表管理弹窗。"""

    def __init__(self, master, sensors: List[SensorConfig]):
        super().__init__(master)
        self.sensors = copy.deepcopy(sensors)
        self.result: Optional[List[SensorConfig]] = None

        self.title("传感器配置管理")
        self.geometry("760x440")
        self.configure(bg="#F1F5F9")
        self.transient(master)
        self.grab_set()

        tk.Label(
            self,
            text="可自由增删或编辑每台 RS485 传感器的名称、地址、波特率、解析类型及主画面显示样式。",
            font=("Microsoft YaHei UI", 10),
            fg="#475569",
            bg="#F1F5F9",
        ).pack(anchor="w", padx=18, pady=(14, 8))

        wrap = tk.Frame(self, bg="#FFFFFF", highlightbackground="#E2E8F0", highlightthickness=1)
        wrap.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        cols = ("name", "addr", "baud", "type", "style", "enabled")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", style="History.Treeview")
        for col, text, w, anc in [
            ("name", "名称", 180, "w"),
            ("addr", "地址", 80, "center"),
            ("baud", "波特率", 90, "center"),
            ("type", "传感器类型", 150, "w"),
            ("style", "主画面样式", 140, "w"),
            ("enabled", "启用", 60, "center"),
        ]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anc)
        self.tree.bind("<Double-1>", lambda _e: self._edit())
        self.tree.pack(fill="both", expand=True)

        btns = tk.Frame(self, bg="#F1F5F9")
        btns.pack(fill="x", padx=18, pady=(0, 14))
        tk.Button(btns, text="+ 新增传感器", bg="#E0F2FE", fg="#0369A1", font=("Microsoft YaHei UI", 9, "bold"), relief="solid", bd=1, padx=12, pady=4, command=self._add).pack(side="left")
        tk.Button(btns, text="编辑选中", bg="#FFFFFF", fg="#334155", font=("Microsoft YaHei UI", 9), relief="solid", bd=1, padx=12, pady=4, command=self._edit).pack(side="left", padx=6)
        tk.Button(btns, text="删除选中", bg="#FFFFFF", fg="#DC2626", font=("Microsoft YaHei UI", 9), relief="solid", bd=1, padx=12, pady=4, command=self._delete).pack(side="left")

        tk.Button(btns, text="应用并保存", bg="#0284C7", fg="#FFFFFF", font=("Microsoft YaHei UI", 9, "bold"), relief="flat", padx=16, pady=5, command=self._apply).pack(side="right", padx=(8, 0))
        tk.Button(btns, text="取消", bg="#FFFFFF", fg="#334155", font=("Microsoft YaHei UI", 9), relief="solid", bd=1, padx=14, pady=4, command=self.destroy).pack(side="right")

        self._refresh()

    def _refresh(self) -> None:
        for it in self.tree.get_children():
            self.tree.delete(it)
        for i, s in enumerate(self.sensors):
            spec_lbl = SENSOR_TYPE_SPECS.get(s.sensor_type, {}).get("label", s.sensor_type)
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    s.name,
                    f"0x{s.addr:02X}",
                    s.baud,
                    spec_lbl,
                    WIDGET_STYLE_LABELS.get(s.widget_style, s.widget_style),
                    "是" if s.enabled else "否",
                ),
            )

    def _selected_index(self) -> int:
        sel = self.tree.selection()
        return int(sel[0]) if sel else -1

    def _add(self) -> None:
        next_addr = max([s.addr for s in self.sensors], default=0) + 1
        color = DEFAULT_COLORS[len(self.sensors) % len(DEFAULT_COLORS)]
        new_s = SensorConfig(
            id=f"sensor_{uuid.uuid4().hex[:6]}",
            name=f"传感器 {len(self.sensors) + 1}",
            addr=min(247, next_addr),
            baud=4800,
            sensor_type="temp_humi",
            widget_style="wave_ball",
            color=color,
        )
        dlg = _SensorEditDialog(self, new_s)
        self.wait_window(dlg)
        if dlg.result:
            self.sensors.append(dlg.result)
            self._refresh()

    def _edit(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        dlg = _SensorEditDialog(self, self.sensors[idx])
        self.wait_window(dlg)
        if dlg.result:
            self.sensors[idx] = dlg.result
            self._refresh()

    def _delete(self) -> None:
        idx = self._selected_index()
        if idx < 0:
            return
        if messagebox.askyesno("确认删除", f"确定删除【{self.sensors[idx].name}】吗？", parent=self):
            self.sensors.pop(idx)
            self._refresh()

    def _apply(self) -> None:
        if not self.sensors:
            messagebox.showwarning("提示", "请至少保留 1 台传感器", parent=self)
            return
        addrs = [s.addr for s in self.sensors if s.enabled]
        if len(addrs) != len(set(addrs)):
            messagebox.showwarning("提示", "已启用的传感器存在重复地址，请检查后再保存。", parent=self)
            return
        self.result = self.sensors
        self.destroy()
