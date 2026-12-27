# -*- coding: utf-8 -*-
"""Copy the active base Python installation beside the packaged GUI."""
from pathlib import Path
import shutil
import sys

if len(sys.argv) != 2:
    raise SystemExit("用法：python copy_runtime.py <目标目录>")

source = Path(sys.base_prefix).resolve()
target = Path(sys.argv[1]).resolve()

if not (source / "python.exe").is_file():
    raise SystemExit(f"没有在 Python 安装目录找到 python.exe：{source}")

if target.exists():
    shutil.rmtree(target)

def ignore(directory, names):
    ignored = set()
    for name in names:
        low = name.lower()
        if low in {"__pycache__", "tests", "test", "idlelib", "ensurepip", "tkinter"}:
            ignored.add(name)
        elif low.endswith((".pyc", ".pyo")):
            ignored.add(name)
    return ignored

print(f"复制 Python 运行环境：{source}")
print(f"目标目录：{target}")
shutil.copytree(source, target, ignore=ignore)
print("Python 运行环境复制完成。")
