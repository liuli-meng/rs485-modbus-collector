# RS485 多传感器实时采集系统

基于 Python（`Tkinter + Pillow + pyserial`）开发的 RS485 Modbus-RTU 多传感器实时数据采集桌面软件，支持**真实串口轮询**、**无硬件模拟演示**、**动态仪表盘**、**历史数据实时列表（SQLite 持久化）**、**CSV 导出**以及**单文件 `.exe` 打包**。

## 功能特性

- **主画面（实时监控）**
  - 顶部栏显示 `COM口编号`（自动扫描刷新）、`传感器数量`、`波特率`（支持 `1200 ~ 115200`，含 `4300`）
  - 支持切换 `模拟数据（无硬件演示）` 与 `真实串口（RS485 Modbus）`
  - 采样间隔可调（默认 `1.0s`），支持同步写入按日 CSV
  - 2×2 动态仪表卡片（2x 超采样抗锯齿渲染）：
    - **圆形水波球**：双层正弦波浪 + “实时值”显示
    - **竖直液位柱**：斜纹液体肌理 + 波浪液面 + 刻度 + 红色告警阈值线
    - **圆弧仪表盘**：量程刻度 + 警戒段提示
    - **实时趋势折线图**：面积渐变填充 + 最值提示
  - 点击任意传感器卡片即可弹出对应的历史数据子画面（支持多子画面同时实时刷新）

- **子画面（历史数据）**
  - 顶部展示该传感器的**名称**、**Modbus 地址**、**波特率**、**串口**及寄存器说明
  - 实时统计条：最新值、最小值、最大值、平均值、记录总数
  - 历史数据列表严格三列：`编号` | `时间 YYYY-MM-DD-HH-MM-SS` | `数值`
  - 支持关键字筛选、置顶最新、导出 CSV、清空历史
  - 所有采集数据实时持久化到 `data/gui_history.db`（打包后位于 `.exe` 同级目录）

- **灵活扩展**
  - 内置 `传感器配置` 管理窗口，可自由增删改传感器名称、地址、波特率、解析类型、显示样式、量程与告警阈值
  - 支持**自定义传感器**（自由配置起始寄存器、倍率、有符号/无符号）
  - 同一总线上不同传感器使用不同波特率时，后台线程自动切换波特率轮询

## 预置传感器与寄存器对照表

> 已在真实 CH340 USB 转 RS485 + 普锐森社/仁科系列传感器上实测验证（`4800 bps, 8N1`）。

| 地址 | 传感器 | 类型标识 | 寄存器与解析规则 |
| :---: | :--- | :--- | :--- |
| `0x01` | 温湿度传感器 | `temp_humi` | `0x0000` 湿度 ×0.1 (`%RH`)，`0x0001` 温度 有符号 ×0.1 (`℃`) |
| `0x02` | CO2 传感器 | `single_co2` | `0x0000` CO2 (`ppm`)（单 CO2 型号） |
| `0x03` | 噪声传感器 | `noise` | `0x0000` 噪声 ×0.1 (`dB`，量程 `30~130 dB`) |
| `0x04` | 光照传感器 | `light_single` | `0x0006` 光照(百 Lux) ×100 (`Lux`) |

> **多台传感器接同一总线提示**：出厂默认地址通常都是 `0x01`，同时接入会导致抢答撞帧（CRC 校验失败）。请先逐台单独接入，使用 `src/set_addr.py` 写寄存器 `0x07D0` 改成不同地址（`0x01~0x04`）后再并接回总线。

## 快速使用

### 方式一：直接运行 `.exe`（推荐）
前往 **Releases** 下载 `RS485实时数据采集系统.exe`（与可选的 `sensors_config.json` 放同级目录），双击即可运行，无需安装 Python。

### 方式二：源码运行
```bash
pip install -r requirements.txt

# 启动界面（读取 gui_app/sensors_config.json）
python gui_app/app.py

# 启动并自动以模拟模式演示采集
python gui_app/app.py --demo
```

Windows 下也可直接双击 `启动可视化采集软件.bat`。

### 自行打包 `.exe`
```bash
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --noconsole --name "RS485实时数据采集系统" \
  --hidden-import serial.tools.list_ports \
  --hidden-import PIL.ImageTk \
  --hidden-import PIL.ImageChops \
  gui_app/app.py
```

## 目录结构

```text
├── gui_app/                 # 桌面 GUI 主程序
│   ├── app.py               # 程序入口（高分屏适配）
│   ├── main_window.py       # 主画面（2×2 实时仪表卡片）
│   ├── detail_dialog.py     # 子画面（历史数据列表）
│   ├── config_dialog.py     # 传感器增删改配置窗口
│   ├── renderers.py         # Pillow 2x 超采样抗锯齿仪表渲染
│   ├── collector.py         # 后台 RS485 Modbus-RTU 采集与模拟线程
│   ├── models.py            # 配置模型、寄存器解析与 SQLite 存储
│   └── sensors_config.json  # 默认传感器配置
├── src/                     # 命令行调试与改地址工具
│   ├── modbus485.py         # CRC16 与 Modbus-RTU 基础库
│   ├── scan.py              # 串口与地址扫描
│   ├── set_addr.py          # 修改设备地址 / 波特率（0x07D0 / 0x07D1）
│   ├── read.py / watch.py   # 命令行单次 / 持续采集
│   └── 测*.py               # 单传感器快速测试脚本
├── 启动可视化采集软件.bat     # Windows 一键启动脚本
├── requirements.txt         # Python 依赖
└── .gitignore               # Git 忽略规则
```
