"""双人棋类对战平台。业务层不依赖任何界面或第三方库。"""
import os
from pathlib import Path
import sys

# Windows上的部分Conda安装未激活环境时，不会自动加入其SQLite/Tk依赖目录。
# 仅为当前解释器进程注册自身安装目录，不改动系统PATH或系统设置。
_native_library_handle = None
_native_sqlite_library = None
if os.name == "nt" and hasattr(os,"add_dll_directory"):
    _native_library_directory = Path(sys.prefix)/"Library/bin"
    if _native_library_directory.is_dir():
        _native_library_handle = os.add_dll_directory(str(_native_library_directory))
        if (_native_library_directory/"sqlite3.dll").is_file():
            import ctypes
            _native_sqlite_library = ctypes.WinDLL(str(_native_library_directory/"sqlite3.dll"))

__version__ = "2.0.0"
