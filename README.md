# RS485 多传感器实时采集系统

![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![Protocol](https://img.shields.io/badge/Protocol-Modbus--RTU-orange) ![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey) ![License](https://img.shields.io/badge/License-MIT-green)

基于 Python（`Tkinter + Pillow + pyserial`）的 RS485 Modbus-RTU 多传感器实时采集上位机。支持**真实串口轮询**、**无硬件模拟演示**、**动态仪表盘**、**历史数据子画面**、**SQLite 持久化**、**CSV 导出**与**单文件 `.exe` 免安装运行**。

> 接传感器就能跑真机，没传感器也能先切「模拟数据（演示）」看完整效果。

## 界面预览

![主界面：四种动态仪表组件与实时趋势](screenshots/gui_dashboard.png)

## 下载与快速使用

### 方式一：直接下载 exe（推荐）

前往 [Releases](https://github.com/liuli-meng/rs485-modbus-collector/releases) 下载 `RS485-Modbus-Collector.exe`（约 20 MB 单文件免安装版，下载后可自行改回中文名），双击即可运行（无需安装 Python）。

- 默认配置位于 exe 同级目录的 `sensors_config.json`（不存在时会自动生成默认配置）。
- 没接传感器时，把顶部「数据源」切到 **模拟数据（演示）**，点「开始采集」即可预览全部仪表效果（默认配置已开启模拟模式）。
- 历史数据保存在 exe 同级目录的 `data/gui_history.db`。

### 方式二：源码运行

```bash
pip install -r requirements.txt

# 启动图形界面
python gui_app/app.py

# 启动并自动开始演示采集（无需硬件）
python gui_app/app.py --demo
```

Windows 下也可直接双击 `启动可视化采集软件.bat`。

## 功能特性

- **实时监控主画面（2×2 动态仪表）**
  - 圆形水波球（双层正弦波浪 + 实时值）、竖直液位柱（斜纹肌理 + 告警阈值红线）、圆弧仪表盘（量程刻度 + 警戒段）、实时趋势折线图（面积渐变 + 最值提示）。
  - Pillow 2x 超采样抗锯齿渲染；支持 1200~115200 bps 波特率（含部分变送器常用的 4300 bps）。
  - 点击任意传感器卡片弹出**历史数据子画面**：实时统计最值/均值、关键字筛选、置顶最新、导出 CSV、清空历史，可同时打开多个子画面刷新。
- **多传感器混接**
  - 内置配置管理窗口，可增删改传感器名称、Modbus 地址、波特率、解析类型、量程与告警阈值。
  - 支持自定义起始寄存器、寄存器数量、倍率、有符号/无符号解析；同一总线上不同波特率的设备后台自动切换波特率轮询。
- **命令行调试与设备维护工具（`src/`）**
  - `scan.py` 扫描可用串口/波特率/在线设备地址，`set_addr.py` 修改设备站地址（`0x07D0`）与波特率（`0x07D1`）。
  - `watch.py` 持续轮询并写入按日 CSV，支持超阈值 SMTP 邮件告警（可选，默认关闭，配置见 `src/config.py`，不要把真实授权码提交到公开仓库）。
  - 根目录 `看数据.bat`、`测温湿度.bat`、`看寄存器.bat` 等一键小脚本方便现场排查接线。

## 预置传感器与寄存器对照

> 已在真实 CH340 USB 转 RS485 转换器 + 普锐森社/仁科系列变送器上实测（`4800 bps, 8N1`）。

| 地址 | 传感器 | 类型标识 | 寄存器与解析规则 |
| :---: | :--- | :--- | :--- |
| `0x01` | 温湿度传感器 | `temp_humi` | `0x0000` 湿度 ×0.1 (`%RH`)，`0x0001` 温度有符号 ×0.1 (`℃`) |
| `0x02` | CO2 传感器 | `single_co2` | `0x0000` CO2 (`ppm`，单 CO2 型号) |
| `0x03` | 噪声传感器 | `noise` | `0x0000` 噪声 ×0.1 (`dB`，量程 `30~130 dB`) |
| `0x04` | 光照传感器 | `light_single` | `0x0006` 光照(百 Lux) ×100 (`Lux`) |

> **多设备并接前必读**：这类变送器出厂默认站地址几乎都是 `0x01`，直接并到一条总线上会抢答撞帧（CRC 校验失败）。请先**逐台单独接入**，用 `src/set_addr.py` 改成不同地址（如 `0x01`~`0x04`）后再一起并回总线。

## 自行打包 exe

```bash
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --noconsole --name "RS485实时数据采集系统" \
  --hidden-import serial.tools.list_ports \
  --hidden-import PIL.ImageTk \
  --hidden-import PIL.ImageChops \
  --icon gui_app/app_icon.ico \
  gui_app/app.py
```

## 目录结构

```text
├── gui_app/                   # 桌面 GUI 主程序
│   ├── app.py                 # 入口（高分屏 DPI 适配，--demo 自动演示）
│   ├── main_window.py         # 主画面与顶部工具栏
│   ├── detail_dialog.py       # 历史数据子画面
│   ├── config_dialog.py       # 传感器配置窗口
│   ├── renderers.py           # Pillow 2x 超采样抗锯齿仪表渲染
│   ├── collector.py           # 后台 Modbus-RTU 轮询与模拟线程
│   ├── models.py              # 配置模型、寄存器解析与 SQLite 存储
│   └── sensors_config.json    # 默认传感器配置
├── src/                       # 命令行调试、扫描、改地址、邮件告警工具
├── screenshots/               # README 展示截图
└── requirements.txt           # Python 依赖
```

## 开源协议

[MIT License](LICENSE)。文中提及的传感器型号名称归对应厂商所有，本仓库不附带厂商说明书文件。
