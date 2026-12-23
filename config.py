"""应用配置：保存在数据目录 config.json，支持可选的大模型接入。"""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path

DEFAULTS = {
    "llm": {
        "enabled": False,
        "base_url": "https://api.deepseek.com/v1",
        "api_key": "",
        "model": "deepseek-chat",
        "timeout": 40,
    },
    "qa": {"top_k": 5},
}

_lock = threading.Lock()


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class ConfigStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> dict:
        with _lock:
            raw = {}
            if self.path.exists():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                except Exception:
                    raw = {}
            return _merge(DEFAULTS, raw if isinstance(raw, dict) else {})

    def save(self, patch: dict) -> dict:
        with _lock:
            current = {}
            if self.path.exists():
                try:
                    current = json.loads(self.path.read_text(encoding="utf-8"))
                except Exception:
                    current = {}
            merged = _merge(_merge(DEFAULTS, current), patch or {})
            self.path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
            return merged

    def public(self) -> dict:
        cfg = self.load()
        cfg["llm"]["api_key"] = ""
        cfg["llm"]["has_api_key"] = bool(self.load().get("llm", {}).get("api_key"))
        return cfg
