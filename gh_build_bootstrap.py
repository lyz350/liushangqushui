#! python3
# -*- coding: utf-8 -*-
"""Rhino 命令行入口：先把异常写进 gh_bootstrap_error.txt，再运行 build_gh_definition.main()。

run_gh_build.ps1 把本文件复制到 ASCII 临时路径后交给 _-RunPythonScript，避免中文路径在
Rhino 命令行参数中被截断；项目目录通过环境变量 LIUSHANG_DIR 传入。
"""
import os
import sys
import traceback

here = os.environ.get("LIUSHANG_DIR") or os.path.dirname(os.path.abspath(__file__))
err = os.path.join(here, "gh_bootstrap_error.txt")
try:
    if here not in sys.path:
        sys.path.insert(0, here)
    os.chdir(here)
    import importlib
    import build_gh_definition as bgd
    importlib.reload(bgd)
    bgd.main()
    if os.path.exists(err):
        os.remove(err)
except Exception:  # noqa: BLE001
    with open(err, "w", encoding="utf-8") as fh:
        fh.write(traceback.format_exc())
