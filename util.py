"""通用小工具：文件名清洗、时间戳、输出路径分配。"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_cn() -> str:
    d = datetime.now()
    return f"{d.year}年{d.month}月{d.day}日"


def safe_slug(text: str, max_len: int = 24, default: str = "工程") -> str:
    cleaned = _BAD.sub("", (text or "").strip()).replace(" ", "")
    return (cleaned[:max_len] or default)


def unique_path(directory: Path, stem: str, suffix: str) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / f"{stem}{suffix}"
    n = 2
    while candidate.exists():
        candidate = directory / f"{stem}_{n}{suffix}"
        n += 1
    return candidate
