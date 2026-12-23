"""运行时路径解析：兼容源码运行与 PyInstaller 冻结运行。"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_DIR_ENV = "JZAGENT_DATA_DIR"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """打包后的只读资源根目录（PyInstaller _MEIPASS）或源码项目根目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[1]


def data_file(name: str) -> Path:
    return resource_dir() / "jzagent" / "data" / name


def web_dir() -> Path:
    return resource_dir() / "jzagent" / "web"


def default_data_dir() -> Path:
    env = os.environ.get(APP_DIR_ENV)
    if env:
        return Path(env).expanduser().resolve()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "JZAgent"


class AppPaths:
    """应用可写目录集合：配置、输出、日志。"""

    def __init__(self, data_dir: Path | str | None = None):
        self.root = Path(data_dir).expanduser().resolve() if data_dir else default_data_dir()
        self.outputs = self.root / "outputs"
        self.logs = self.root / "logs"
        self.config_file = self.root / "config.json"
        self.ensure()

    def ensure(self) -> None:
        self.outputs.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(parents=True, exist_ok=True)


def setup_logging(paths: AppPaths, verbose: bool = False) -> logging.Logger:
    logger = logging.getLogger("jzagent")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        fh = RotatingFileHandler(paths.logs / "jz-agent.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
        if sys.stderr is not None and getattr(sys.stderr, "isatty", lambda: False)():
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            logger.addHandler(sh)
    return logger
