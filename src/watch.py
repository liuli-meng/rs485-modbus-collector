# -*- coding: utf-8 -*-
"""持续采集：每 N 秒轮询一圈，写 CSV，超阈值发邮件。

用法：
    python watch.py            # 一直采，Ctrl+C 停
    python watch.py --sim      # 无硬件自测
    python watch.py --mail     # 顺便测试告警邮件
"""
import csv
import os
import smtplib
import sys
import time
from datetime import datetime
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

import config
from modbus485 import DEVICE_TYPES, FakeSerial, ModbusError, open_port, read_device

UNITS = {"humidity": "%RH", "temperature": "℃", "co2": "ppm",
         "lux": "Lux", "noise_db": "dB"}

_last_alarm = {}   # (设备, 字段) -> 上次报警时间戳


# ---------------- CSV ----------------
def csv_path():
    os.makedirs(config.CSV_DIR, exist_ok=True)
    return os.path.join(config.CSV_DIR, f"{datetime.now():%Y-%m-%d}.csv")


def ensure_header(path, fields):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(["时间"] + fields)


def append_row(path, row):
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(row)


# ---------------- 邮件 ----------------
def send_mail(subject, body):
    if not config.MAIL_ENABLED:
        print(f"  [邮件未启用] {subject} | {body}")
        return
    if not config.MAIL_PASS:
        print("  [邮件] config.py 里 MAIL_PASS 没填授权码，跳过")
        return

    msg = MIMEText(body, "plain", "utf-8")
    msg["From"] = formataddr(("485告警", config.MAIL_USER))
    msg["To"] = ", ".join(config.MAIL_TO)
    msg["Subject"] = Header(subject, "utf-8")

    try:
        if config.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=10)
        else:
            server = smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10)
            server.starttls()
        server.login(config.MAIL_USER, config.MAIL_PASS)
        server.sendmail(config.MAIL_USER, config.MAIL_TO, msg.as_string())
        server.quit()
        print(f"  [OK] 邮件已发: {subject}")
    except Exception as e:
        print(f"  [!!] 邮件发送失败: {type(e).__name__} {e}")


def check_alarm(dev_name, values):
    now = time.time()
    for d_name, field, op, th in config.ALARM_RULES:
        if d_name != dev_name or field not in values:
            continue
        v = values[field]
        hit = (v > th) if op == ">" else (v < th) if op == "<" else False
        if not hit:
            continue
        key = (dev_name, field)
        if now - _last_alarm.get(key, 0) < config.ALARM_COOLDOWN:
            continue
        _last_alarm[key] = now
        send_mail(
            f"[485告警] {dev_name} {field} {op}{th}",
            f"设备：{dev_name}\n字段：{field}\n当前值：{v}{UNITS.get(field,'')}\n"
            f"阈值：{op} {th}{UNITS.get(field,'')}\n时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        )


# ---------------- 主循环 ----------------
def main():
    sim = "--sim" in sys.argv
    port, baud = config.PORT, config.BAUD
    if not port and not sim:
        print("config.py 里 PORT 还没填。先跑 python scan.py。")
        return

    ser = FakeSerial() if sim else open_port(port, baud, timeout=0.5,
                                             databits=config.DATABITS,
                                             parity=config.PARITY,
                                             stopbits=config.STOPBITS)
    fields, names = [], []
    for dev in config.DEVICES:
        spec = DEVICE_TYPES.get(dev["type"])
        if not spec:
            continue
        names.append(dev["name"])
        fields += [f"{dev['name']}.{f[0]}" for f in spec["fields"]]

    path = csv_path()
    ensure_header(path, fields)
    print(f"{'[模拟]' if sim else f'{port} @ {baud}bps'}")
    print(f"设备: {', '.join(names)}   间隔 {config.INTERVAL}s   CSV: {path}")
    print("Ctrl+C 停止\n")

    if "--mail" in sys.argv:
        send_mail("[485测试] 邮件通道测试", "收到这封说明 SMTP 配置没问题。")

    try:
        while True:
            row = [datetime.now().strftime("%Y-%m-%d %H:%M:%S")]
            for dev in config.DEVICES:
                if dev["type"] not in DEVICE_TYPES:
                    continue
                try:
                    values = read_device(ser, dev["addr"], dev["type"])
                    row += [values.get(f[0], "") for f in DEVICE_TYPES[dev["type"]]["fields"]]
                    print(f"  {datetime.now():%H:%M:%S} {dev['name']}: " +
                          "  ".join(f"{k}={v}{UNITS.get(k,'')}" for k, v in values.items()))
                    check_alarm(dev["name"], values)
                except ModbusError as e:
                    row += [""] * len(DEVICE_TYPES[dev["type"]]["fields"])
                    print(f"  {datetime.now():%H:%M:%S} {dev['name']}: [!!] {e}")
            append_row(path, row)
            time.sleep(config.INTERVAL)
    except KeyboardInterrupt:
        print("\n已停止。数据在 " + path)
    finally:
        if not sim:
            ser.close()


if __name__ == "__main__":
    main()
