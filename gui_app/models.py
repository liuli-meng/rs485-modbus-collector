# -*- coding: utf-8 -*-
"""传感器配置模型、寄存器解析规则与 SQLite 历史存储。"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    PROJECT_ROOT = _APP_DIR
    DATA_DIR = os.path.join(_APP_DIR, "data")
    CONFIG_PATH = os.path.join(_APP_DIR, "sensors_config.json")
else:
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR = os.path.join(PROJECT_ROOT, "data")
    CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sensors_config.json")
DB_PATH = os.path.join(DATA_DIR, "gui_history.db")

TIME_FORMAT = "%Y-%m-%d-%H-%M-%S"

# 预置传感器类型定义（寄存器地址依据项目 docs 手册与实测脚本 src/测*.py）
SENSOR_TYPE_SPECS: Dict[str, Dict[str, Any]] = {
    "temp_humi": {
        "label": "温湿度传感器",
        "start_reg": 0x0000,
        "reg_count": 2,
        "reg_desc": "0x0000 湿度×0.1, 0x0001 温度×0.1",
        "unit": "%RH",
        "min_val": 0.0,
        "max_val": 100.0,
        "alarm_high": 85.0,
        "decimals": 1,
        "primary_field": "humidity",
        "fields": [
            {"key": "humidity", "label": "湿度", "offset": 0, "signed": False, "scale": 0.1, "unit": "%RH"},
            {"key": "temperature", "label": "温度", "offset": 1, "signed": True, "scale": 0.1, "unit": "℃"},
        ],
    },
    "co2_th": {
        "label": "CO2 温湿度传感器",
        "start_reg": 0x0000,
        "reg_count": 3,
        "reg_desc": "0x0000 湿度×0.1, 0x0001 温度×0.1, 0x0002 CO2",
        "unit": "ppm",
        "min_val": 0.0,
        "max_val": 2000.0,
        "alarm_high": 1200.0,
        "decimals": 0,
        "primary_field": "co2",
        "fields": [
            {"key": "humidity", "label": "湿度", "offset": 0, "signed": False, "scale": 0.1, "unit": "%RH"},
            {"key": "temperature", "label": "温度", "offset": 1, "signed": True, "scale": 0.1, "unit": "℃"},
            {"key": "co2", "label": "CO2", "offset": 2, "signed": False, "scale": 1.0, "unit": "ppm"},
        ],
    },
    "noise": {
        "label": "噪声传感器",
        "start_reg": 0x0000,
        "reg_count": 1,
        "reg_desc": "0x0000 噪声×0.1 (量程 30~130 dB)",
        "unit": "dB",
        "min_val": 30.0,
        "max_val": 130.0,
        "alarm_high": 85.0,
        "decimals": 1,
        "primary_field": "noise_db",
        "fields": [
            {"key": "noise_db", "label": "噪声", "offset": 0, "signed": False, "scale": 0.1, "unit": "dB"},
        ],
    },
    "light_single": {
        "label": "光照传感器 (0x0006)",
        "start_reg": 0x0006,
        "reg_count": 1,
        "reg_desc": "0x0006 光照(百Lux)×100",
        "unit": "Lux",
        "min_val": 0.0,
        "max_val": 100000.0,
        "alarm_high": 80000.0,
        "decimals": 0,
        "primary_field": "lux",
        "fields": [
            {"key": "lux", "label": "光照", "offset": 0, "signed": False, "scale": 100.0, "unit": "Lux"},
        ],
    },
    "light_th": {
        "label": "光照温湿度传感器",
        "start_reg": 0x0000,
        "reg_count": 3,
        "reg_desc": "0x0000 湿度×0.1, 0x0001 温度×0.1, 0x0002 光照",
        "unit": "Lux",
        "min_val": 0.0,
        "max_val": 65535.0,
        "alarm_high": 50000.0,
        "decimals": 0,
        "primary_field": "lux",
        "fields": [
            {"key": "humidity", "label": "湿度", "offset": 0, "signed": False, "scale": 0.1, "unit": "%RH"},
            {"key": "temperature", "label": "温度", "offset": 1, "signed": True, "scale": 0.1, "unit": "℃"},
            {"key": "lux", "label": "光照", "offset": 2, "signed": False, "scale": 1.0, "unit": "Lux"},
        ],
    },
    "single_co2": {
        "label": "单 CO2 传感器",
        "start_reg": 0x0000,
        "reg_count": 1,
        "reg_desc": "0x0000 CO2 (ppm)",
        "unit": "ppm",
        "min_val": 0.0,
        "max_val": 2000.0,
        "alarm_high": 1200.0,
        "decimals": 0,
        "primary_field": "co2",
        "fields": [
            {"key": "co2", "label": "CO2", "offset": 0, "signed": False, "scale": 1.0, "unit": "ppm"},
        ],
    },
    "custom": {
        "label": "自定义传感器",
        "start_reg": 0x0000,
        "reg_count": 1,
        "reg_desc": "自定义寄存器与倍率",
        "unit": "",
        "min_val": 0.0,
        "max_val": 100.0,
        "alarm_high": 80.0,
        "decimals": 1,
        "primary_field": "value",
        "fields": [
            {"key": "value", "label": "数值", "offset": 0, "signed": False, "scale": 0.1, "unit": ""},
        ],
    },
}

WIDGET_STYLE_LABELS = {
    "wave_ball": "水波球（图2左上）",
    "tank_bar": "液位柱（图2右上）",
    "arc_gauge": "圆弧仪表盘",
    "spark_chart": "实时趋势曲线",
}

DEFAULT_COLORS = ["#0EA5E9", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4"]

BAUD_RATES = [1200, 2400, 4300, 4800, 9600, 19200, 38400, 57600, 115200]


@dataclass
class SensorConfig:
    id: str
    name: str
    addr: int
    baud: int = 4800
    sensor_type: str = "temp_humi"
    widget_style: str = "wave_ball"
    unit: str = "%RH"
    min_val: float = 0.0
    max_val: float = 100.0
    alarm_high: float = 85.0
    decimals: int = 1
    color: str = "#0EA5E9"
    enabled: bool = True
    # 自定义寄存器覆盖（当 sensor_type == "custom" 或用户自定义时生效）
    start_reg: Optional[int] = None
    reg_count: Optional[int] = None
    scale: Optional[float] = None
    signed: bool = False

    def effective_start_reg(self) -> int:
        if self.start_reg is not None:
            return int(self.start_reg)
        return int(SENSOR_TYPE_SPECS.get(self.sensor_type, SENSOR_TYPE_SPECS["custom"])["start_reg"])

    def effective_reg_count(self) -> int:
        if self.reg_count is not None:
            return max(1, int(self.reg_count))
        return int(SENSOR_TYPE_SPECS.get(self.sensor_type, SENSOR_TYPE_SPECS["custom"])["reg_count"])

    def effective_reg_desc(self) -> str:
        if self.sensor_type == "custom" or self.start_reg is not None or self.scale is not None:
            sc = self.scale if self.scale is not None else 1.0
            s_flag = "有符号" if self.signed else "无符号"
            return f"0x{self.effective_start_reg():04X} ({self.effective_reg_count()}字, {s_flag}, ×{sc:g})"
        return SENSOR_TYPE_SPECS.get(self.sensor_type, {}).get("reg_desc", "")

    def decode_regs(self, regs: List[int]) -> Tuple[float, Dict[str, Any]]:
        """把读到的寄存器原始值解析为 (主数值, 全部字段字典)。"""
        if self.sensor_type == "custom":
            raw = regs[0] if regs else 0
            if self.signed and raw >= 0x8000:
                raw -= 0x10000
            sc = self.scale if self.scale is not None else 1.0
            val = round(raw * sc, max(0, self.decimals))
            return float(val), {"value": val}

        spec = SENSOR_TYPE_SPECS.get(self.sensor_type, SENSOR_TYPE_SPECS["custom"])
        fields_out: Dict[str, Any] = {}
        for f in spec["fields"]:
            idx = f["offset"]
            if idx >= len(regs):
                continue
            raw = regs[idx]
            if f["signed"] and raw >= 0x8000:
                raw -= 0x10000
            sc = self.scale if (self.scale is not None and f["key"] == spec["primary_field"]) else f["scale"]
            val = raw * sc
            fields_out[f["key"]] = int(round(val)) if sc >= 1.0 else round(val, 2)

        primary_key = spec["primary_field"]
        primary_val = float(fields_out.get(primary_key, 0.0))
        return primary_val, fields_out

    def format_value(self, value: float) -> str:
        if self.decimals <= 0:
            return f"{int(round(value))}"
        return f"{value:.{self.decimals}f}"

    def format_display(self, value: float, extras: Optional[Dict[str, Any]] = None) -> str:
        """用于子画面『数值』列与主卡片显示的文本。"""
        base = f"{self.format_value(value)} {self.unit}".strip()
        if not extras:
            return base
        spec = SENSOR_TYPE_SPECS.get(self.sensor_type, {})
        primary_key = spec.get("primary_field")
        parts = []
        for f in spec.get("fields", []):
            k = f["key"]
            if k == primary_key or k not in extras:
                continue
            v = extras[k]
            parts.append(f"{f['label']} {v}{f['unit']}")
        if parts:
            return f"{base}  ({', '.join(parts)})"
        return base

    def format_subtitle(self, extras: Optional[Dict[str, Any]]) -> str:
        if not extras:
            return ""
        spec = SENSOR_TYPE_SPECS.get(self.sensor_type, {})
        primary_key = spec.get("primary_field")
        parts = []
        for f in spec.get("fields", []):
            k = f["key"]
            if k == primary_key or k not in extras:
                continue
            parts.append(f"{f['label']} {extras[k]}{f['unit']}")
        return "  ·  ".join(parts)


def default_sensors() -> List[SensorConfig]:
    """默认预置 4 台传感器（对应项目内 4 个实测脚本与图2 的 2×2 布局）。"""
    return [
        SensorConfig(
            id="sensor_1",
            name="温湿度传感器",
            addr=0x01,
            baud=4800,
            sensor_type="temp_humi",
            widget_style="wave_ball",
            unit="%RH",
            min_val=0.0,
            max_val=100.0,
            alarm_high=80.0,
            decimals=1,
            color="#0EA5E9",
        ),
        SensorConfig(
            id="sensor_2",
            name="CO2 传感器",
            addr=0x02,
            baud=4800,
            sensor_type="single_co2",
            widget_style="tank_bar",
            unit="ppm",
            min_val=0.0,
            max_val=2000.0,
            alarm_high=1200.0,
            decimals=0,
            color="#10B981",
        ),
        SensorConfig(
            id="sensor_3",
            name="噪声传感器",
            addr=0x03,
            baud=4800,
            sensor_type="noise",
            widget_style="arc_gauge",
            unit="dB",
            min_val=30.0,
            max_val=130.0,
            alarm_high=85.0,
            decimals=1,
            color="#F59E0B",
        ),
        SensorConfig(
            id="sensor_4",
            name="光照传感器",
            addr=0x04,
            baud=4800,
            sensor_type="light_single",
            widget_style="spark_chart",
            unit="Lux",
            min_val=0.0,
            max_val=100000.0,
            alarm_high=85000.0,
            decimals=0,
            color="#8B5CF6",
        ),
    ]


@dataclass
class AppConfig:
    port: str = "COM3"
    baud: int = 4800
    interval: float = 1.0
    sim_mode: bool = True
    save_csv: bool = False
    sensors: List[SensorConfig] = field(default_factory=default_sensors)


def load_config() -> AppConfig:
    if not os.path.exists(CONFIG_PATH):
        cfg = AppConfig()
        save_config(cfg)
        return cfg
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        sensors = []
        for item in raw.get("sensors", []):
            valid = {k: v for k, v in item.items() if k in SensorConfig.__dataclass_fields__}
            sensors.append(SensorConfig(**valid))
        if not sensors:
            sensors = default_sensors()
        return AppConfig(
            port=raw.get("port", "COM3"),
            baud=int(raw.get("baud", 4800)),
            interval=float(raw.get("interval", 1.0)),
            sim_mode=bool(raw.get("sim_mode", True)),
            save_csv=bool(raw.get("save_csv", False)),
            sensors=sensors,
        )
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig) -> None:
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    payload = {
        "port": cfg.port,
        "baud": cfg.baud,
        "interval": cfg.interval,
        "sim_mode": cfg.sim_mode,
        "save_csv": cfg.save_csv,
        "sensors": [asdict(s) for s in cfg.sensors],
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


@dataclass
class ReadingRecord:
    seq: int
    sensor_id: str
    timestamp: str  # YYYY-MM-DD-HH-MM-SS
    value: float
    display: str
    extras: Dict[str, Any] = field(default_factory=dict)
    raw_hex: str = ""
    is_sim: bool = True


class HistoryStore:
    """线程安全的 SQLite 历史数据存储（每个传感器独立自增编号）。"""

    def __init__(self, db_path: str = DB_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS readings (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sensor_id TEXT NOT NULL,
                        seq INTEGER NOT NULL,
                        ts TEXT NOT NULL,
                        value REAL NOT NULL,
                        display TEXT NOT NULL,
                        extras_json TEXT,
                        raw_hex TEXT,
                        is_sim INTEGER DEFAULT 1
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_readings_sensor_seq ON readings(sensor_id, seq DESC)"
                )
                conn.commit()

    def append(
        self,
        sensor_id: str,
        value: float,
        display: str,
        extras: Optional[Dict[str, Any]] = None,
        raw_hex: str = "",
        is_sim: bool = True,
        ts: Optional[str] = None,
    ) -> ReadingRecord:
        if ts is None:
            ts = datetime.now().strftime(TIME_FORMAT)
        extras_dict = extras or {}
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM readings WHERE sensor_id = ?",
                    (sensor_id,),
                ).fetchone()
                seq = int(row["max_seq"]) + 1
                conn.execute(
                    """
                    INSERT INTO readings (sensor_id, seq, ts, value, display, extras_json, raw_hex, is_sim)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sensor_id,
                        seq,
                        ts,
                        float(value),
                        display,
                        json.dumps(extras_dict, ensure_ascii=False),
                        raw_hex,
                        1 if is_sim else 0,
                    ),
                )
                conn.commit()
        return ReadingRecord(
            seq=seq,
            sensor_id=sensor_id,
            timestamp=ts,
            value=float(value),
            display=display,
            extras=extras_dict,
            raw_hex=raw_hex,
            is_sim=is_sim,
        )

    def fetch_recent(self, sensor_id: str, limit: int = 500) -> List[ReadingRecord]:
        with self._lock:
            with closing(self._connect()) as conn:
                rows = conn.execute(
                    """
                    SELECT sensor_id, seq, ts, value, display, extras_json, raw_hex, is_sim
                    FROM readings
                    WHERE sensor_id = ?
                    ORDER BY seq DESC
                    LIMIT ?
                    """,
                    (sensor_id, limit),
                ).fetchall()
        out = []
        for r in rows:
            try:
                extras = json.loads(r["extras_json"]) if r["extras_json"] else {}
            except Exception:
                extras = {}
            out.append(
                ReadingRecord(
                    seq=int(r["seq"]),
                    sensor_id=r["sensor_id"],
                    timestamp=r["ts"],
                    value=float(r["value"]),
                    display=r["display"],
                    extras=extras,
                    raw_hex=r["raw_hex"] or "",
                    is_sim=bool(r["is_sim"]),
                )
            )
        return out

    def stats(self, sensor_id: str) -> Dict[str, Any]:
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt, MIN(value) AS mn, MAX(value) AS mx, AVG(value) AS avg
                    FROM readings WHERE sensor_id = ?
                    """,
                    (sensor_id,),
                ).fetchone()
        return {
            "count": int(row["cnt"] or 0),
            "min": float(row["mn"]) if row["mn"] is not None else None,
            "max": float(row["mx"]) if row["mx"] is not None else None,
            "avg": float(row["avg"]) if row["avg"] is not None else None,
        }

    def total_count(self) -> int:
        with self._lock:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM readings").fetchone()
        return int(row["cnt"] or 0)

    def clear_sensor(self, sensor_id: str) -> None:
        with self._lock:
            with closing(self._connect()) as conn:
                conn.execute("DELETE FROM readings WHERE sensor_id = ?", (sensor_id,))
                conn.commit()
