# -*- coding: utf-8 -*-
"""RS485 后台采集线程（纯标准库 threading，无 Qt 依赖）：支持真实串口 Modbus-RTU 与拟真模拟模式。"""
from __future__ import annotations

import csv
import math
import os
import random
import threading
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

from .models import DATA_DIR, TIME_FORMAT, HistoryStore, ReadingRecord, SensorConfig

try:
    import serial
    import serial.tools.list_ports

    HAS_SERIAL = True
except Exception:
    serial = None
    HAS_SERIAL = False


def _crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    return crc


def build_read_frame(addr: int, start: int, count: int) -> bytes:
    body = bytes([addr & 0xFF, 0x03, (start >> 8) & 0xFF, start & 0xFF, (count >> 8) & 0xFF, count & 0xFF])
    c = _crc16_modbus(body)
    return body + bytes([c & 0xFF, (c >> 8) & 0xFF])


def check_crc(frame: bytes) -> bool:
    if len(frame) < 5:
        return False
    return _crc16_modbus(frame[:-2]) == (frame[-2] | (frame[-1] << 8))


def parse_read_response(data: bytes, count: int) -> List[int]:
    if len(data) < 5:
        raise IOError(f"应答太短: {data.hex(' ').upper()}")
    if not check_crc(data):
        raise IOError(f"CRC 校验失败: {data.hex(' ').upper()}")
    func = data[1]
    if func & 0x80:
        codes = {1: "非法功能码", 2: "非法数据地址", 3: "非法数据值", 4: "从站故障"}
        raise IOError(f"设备异常: {codes.get(data[2], hex(data[2]))}")
    n = data[2]
    payload = data[3 : 3 + n]
    if len(payload) != n or n != count * 2:
        raise IOError(f"字节数不符: 期望 {count * 2}，实收 {n}")
    return [(payload[i] << 8) | payload[i + 1] for i in range(0, n, 2)]


def list_serial_ports() -> List[Tuple[str, str]]:
    """返回 [(端口名, 描述), ...]。"""
    if not HAS_SERIAL:
        return []
    result = []
    try:
        for p in serial.tools.list_ports.comports():
            desc = p.description or p.device
            result.append((p.device, desc if p.device in desc else f"{p.device} - {desc}"))
    except Exception:
        return []
    result.sort(key=lambda x: x[0])
    return result


class _SensorSimulator:
    """为每台传感器生成连续平滑、贴近真实环境波动的模拟数据。"""

    def __init__(self):
        self._tick = 0
        self._phase: Dict[str, float] = {}

    def sample(self, sensor: SensorConfig) -> Tuple[float, Dict[str, object], str]:
        self._tick += 1
        ph = self._phase.setdefault(sensor.id, random.uniform(0, math.tau))
        t = self._tick * 0.22 + ph

        st = sensor.sensor_type
        if st == "temp_humi":
            humi = round(max(20.0, min(95.0, 56.0 + 18.0 * math.sin(t * 0.65) + random.uniform(-1.2, 1.2))), 1)
            temp = round(max(10.0, min(40.0, 24.5 + 3.2 * math.cos(t * 0.4) + random.uniform(-0.3, 0.3))), 1)
            raw_hex = f"{sensor.addr:02X} 03 04 {int(humi*10):04X} {int(temp*10):04X} SIM"
            return humi, {"humidity": humi, "temperature": temp}, raw_hex

        if st == "co2_th":
            base = 820.0 + 520.0 * (0.5 + 0.5 * math.sin(t * 0.55))
            co2 = int(max(380, min(1950, base + random.uniform(-25, 25))))
            humi = round(max(25.0, min(90.0, 50.0 + 8.0 * math.sin(t * 0.3) + random.uniform(-0.5, 0.5))), 1)
            temp = round(max(12.0, min(38.0, 23.8 + 2.0 * math.sin(t * 0.25) + random.uniform(-0.2, 0.2))), 1)
            raw_hex = f"{sensor.addr:02X} 03 06 {int(humi*10):04X} {int(temp*10):04X} {co2:04X} SIM"
            return float(co2), {"humidity": humi, "temperature": temp, "co2": co2}, raw_hex

        if st == "noise":
            db = 52.0 + 19.0 * abs(math.sin(t * 0.9)) + random.uniform(-3.0, 6.0)
            if random.random() < 0.08:
                db += random.uniform(10.0, 20.0)
            db = round(max(32.0, min(126.0, db)), 1)
            raw_hex = f"{sensor.addr:02X} 03 02 {int(db*10):04X} SIM"
            return db, {"noise_db": db}, raw_hex

        if st in ("light_single", "light_th"):
            wave = 0.5 + 0.5 * math.sin(t * 0.5)
            lux = int(max(500, min(98000, (12000 + 62000 * wave + random.uniform(-4500, 4500)) // 100 * 100)))
            if st == "light_th":
                humi = round(48.0 + 6.0 * math.sin(t * 0.3), 1)
                temp = round(25.0 + 2.5 * math.cos(t * 0.25), 1)
                raw_hex = f"{sensor.addr:02X} 03 06 {int(humi*10):04X} {int(temp*10):04X} {lux//100:04X} SIM"
                return float(lux), {"humidity": humi, "temperature": temp, "lux": lux}, raw_hex
            raw_hex = f"{sensor.addr:02X} 03 02 {lux//100:04X} SIM"
            return float(lux), {"lux": lux}, raw_hex

        if st == "single_co2":
            co2 = int(max(380, min(1950, 720 + 380 * math.sin(t * 0.45) + random.uniform(-20, 20))))
            raw_hex = f"{sensor.addr:02X} 03 02 {co2:04X} SIM"
            return float(co2), {"co2": co2}, raw_hex

        span = max(1.0, sensor.max_val - sensor.min_val)
        val = sensor.min_val + span * (0.25 + 0.55 * (0.5 + 0.5 * math.sin(t * 0.6))) + random.uniform(-span * 0.03, span * 0.03)
        val = max(sensor.min_val, min(sensor.max_val, val))
        val = round(val, max(0, sensor.decimals))
        return float(val), {"value": val}, f"{sensor.addr:02X} 03 02 SIM"


class CollectorWorker(threading.Thread):
    """后台轮询线程：逐台采集传感器数据并落盘。"""

    def __init__(
        self,
        store: HistoryStore,
        port: str,
        default_baud: int,
        interval: float,
        sim_mode: bool,
        sensors: List[SensorConfig],
        save_csv: bool = False,
        on_reading: Optional[Callable[[ReadingRecord], None]] = None,
        on_error: Optional[Callable[[str, str], None]] = None,
        on_status: Optional[Callable[[str, bool], None]] = None,
        on_cycle: Optional[Callable[[int], None]] = None,
        on_finished: Optional[Callable[[], None]] = None,
    ):
        super().__init__(daemon=True)
        self.store = store
        self.port = port
        self.default_baud = default_baud
        self.interval = max(0.3, float(interval))
        self.sim_mode = sim_mode
        self.sensors = [s for s in sensors if s.enabled]
        self.save_csv = save_csv
        self._on_reading = on_reading
        self._on_error = on_error
        self._on_status = on_status
        self._on_cycle = on_cycle
        self._on_finished = on_finished
        self._stop_event = threading.Event()
        self._sim = _SensorSimulator()

    def stop(self) -> None:
        self._stop_event.set()

    def is_running(self) -> bool:
        return self.is_alive() and not self._stop_event.is_set()

    def _emit_status(self, msg: str, ok: bool) -> None:
        if self._on_status:
            self._on_status(msg, ok)

    def _append_csv(self, sensor: SensorConfig, rec: ReadingRecord) -> None:
        if not self.save_csv:
            return
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            safe_name = "".join(ch if ch.isalnum() or ch in "-_（）()" else "_" for ch in sensor.name)
            path = os.path.join(DATA_DIR, f"GUI_{safe_name}_{datetime.now():%Y-%m-%d}.csv")
            need_header = not os.path.exists(path) or os.path.getsize(path) == 0
            with open(path, "a", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                if need_header:
                    w.writerow(["编号", "时间 YYYY-MM-DD-HH-MM-SS", "传感器", "地址", "波特率", "数值"])
                w.writerow([rec.seq, rec.timestamp, sensor.name, f"0x{sensor.addr:02X}", sensor.baud, rec.display])
        except Exception:
            pass

    def _open_serial(self, baud: int):
        if not HAS_SERIAL:
            raise RuntimeError("未安装 pyserial，请切换为模拟模式或安装 pyserial")
        return serial.Serial(self.port, baudrate=baud, bytesize=8, parity="N", stopbits=1, timeout=0.4)

    def _read_modbus(self, ser, sensor: SensorConfig) -> Tuple[float, Dict[str, object], str]:
        start_reg = sensor.effective_start_reg()
        count = sensor.effective_reg_count()
        frame = build_read_frame(sensor.addr, start_reg, count)
        expect = 3 + count * 2 + 2

        ser.reset_input_buffer()
        ser.reset_output_buffer()
        ser.write(frame)
        ser.flush()
        time.sleep(0.08)

        buf = b""
        deadline = time.time() + 0.55
        while len(buf) < expect and time.time() < deadline:
            chunk = ser.read(expect - len(buf))
            if chunk:
                buf += chunk

        if not buf:
            raise IOError(f"无应答 (0x{sensor.addr:02X})")
        regs = parse_read_response(buf, count)
        primary_val, extras = sensor.decode_regs(regs)
        return primary_val, extras, buf.hex(" ").upper()

    def run(self) -> None:
        ser = None
        cur_baud: Optional[int] = None

        try:
            if self.sim_mode:
                self._emit_status(f"模拟采集中（{len(self.sensors)} 台传感器，间隔 {self.interval:.1f}s）", True)
            else:
                if not self.port:
                    self._emit_status("未选择 COM 口，采集已停止", False)
                    return
                try:
                    ser = self._open_serial(self.default_baud)
                    cur_baud = self.default_baud
                    self._emit_status(f"已连接 {self.port} @ {self.default_baud} bps，轮询采集中", True)
                except Exception as e:
                    self._emit_status(f"串口打开失败 ({self.port}): {e}", False)
                    return

            while not self._stop_event.is_set():
                t0 = time.monotonic()
                for sensor in self.sensors:
                    if self._stop_event.is_set():
                        break
                    try:
                        if self.sim_mode:
                            val, extras, raw_hex = self._sim.sample(sensor)
                        else:
                            target_baud = sensor.baud or self.default_baud
                            if ser is None or cur_baud != target_baud:
                                if ser is not None:
                                    try:
                                        ser.close()
                                    except Exception:
                                        pass
                                ser = self._open_serial(target_baud)
                                cur_baud = target_baud
                                time.sleep(0.08)
                            val, extras, raw_hex = self._read_modbus(ser, sensor)

                        ts = datetime.now().strftime(TIME_FORMAT)
                        display = sensor.format_display(val, extras)
                        rec = self.store.append(
                            sensor_id=sensor.id,
                            value=val,
                            display=display,
                            extras=extras,
                            raw_hex=raw_hex,
                            is_sim=self.sim_mode,
                            ts=ts,
                        )
                        self._append_csv(sensor, rec)
                        if self._on_reading:
                            self._on_reading(rec)
                    except Exception as e:
                        if self._on_error:
                            self._on_error(sensor.id, str(e))
                        if not self.sim_mode and ser is not None:
                            try:
                                ser.reset_input_buffer()
                            except Exception:
                                try:
                                    ser.close()
                                except Exception:
                                    pass
                                ser = None
                                cur_baud = None

                if self._on_cycle:
                    self._on_cycle(self.store.total_count())

                elapsed = time.monotonic() - t0
                remain = max(0.05, self.interval - elapsed)
                self._stop_event.wait(remain)
        finally:
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            self._emit_status("采集已停止", False)
            if self._on_finished:
                self._on_finished()
