# -*- coding: utf-8 -*-
"""485 采集配置。改这里就行，不用动其他文件。"""

import os

# ---------------- 串口参数 ----------------
# 留空 None 表示自动探测（推荐先跑 scan.py 查出实际值再填死）
PORT = "COM3"        # 例如 "COM3"
BAUD = 4800          # 出厂默认 4800
DATABITS = 8
PARITY = "N"         # N / E / O
STOPBITS = 1

# 探测时尝试的波特率顺序
SCAN_BAUDS = [4800, 9600, 2400, 19200, 38400, 57600, 115200, 1200]

# ---------------- 接的设备 ----------------
# type 可选：temp_humi / co2_th / light_th / noise / single_co2
# 同一个总线上地址不能重复
DEVICES = [
    {"name": "温湿度1", "addr": 0x01, "type": "temp_humi"},
    # {"name": "CO2温湿度", "addr": 0x02, "type": "co2_th"},
    # {"name": "光照温湿度", "addr": 0x03, "type": "light_th"},
    # {"name": "噪声",      "addr": 0x04, "type": "noise"},
]

# ---------------- 采集 ----------------
INTERVAL = 5         # 秒，轮询一圈后等待
CSV_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# ---------------- 邮件告警（可选） ----------------
# 用 QQ 邮箱：设置 -> 账户 -> 开启 SMTP 服务 -> 拿到授权码（不是登录密码）
MAIL_ENABLED = False
SMTP_HOST = "smtp.qq.com"
SMTP_PORT = 465          # 465 走 SSL，25 走明文
MAIL_USER = "your_email@example.com"
MAIL_PASS = ""           # 填授权码
MAIL_TO = ["your_email@example.com"]

# 阈值：超过就发一封，冷却 10 分钟避免刷屏
ALARM_RULES = [
    # (设备名, 字段, 比较符, 阈值)
    ("温湿度1", "temperature", ">", 35),
    ("温湿度1", "humidity", ">", 85),
]
ALARM_COOLDOWN = 600     # 秒
