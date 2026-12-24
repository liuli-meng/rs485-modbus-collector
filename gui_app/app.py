# -*- coding: utf-8 -*-
"""RS485 多传感器实时采集桌面软件入口（Tkinter + Pillow）。"""
from __future__ import annotations

import ctypes
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from gui_app.main_window import MainWindow


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> int:
    _enable_dpi_awareness()
    auto_start = "--demo" in sys.argv or "--auto" in sys.argv
    app = MainWindow(auto_start=auto_start)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
