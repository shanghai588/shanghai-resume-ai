# -*- coding: utf-8 -*-
"""本机 Ollama 探测：不需要 Key、不联网（除首次拉模型），装了就能用。"""
from __future__ import annotations

import json
import time
import urllib.request

BASE = "http://127.0.0.1:11434"
_cache: dict = {"at": 0.0, "models": []}
_TTL = 12.0


def models(timeout: float = 1.5) -> list[str]:
    now = time.time()
    if now - _cache["at"] < _TTL:
        return _cache["models"]
    names: list[str] = []
    try:
        with urllib.request.urlopen(f"{BASE}/api/tags", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        names = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        names = []
    _cache.update({"at": now, "models": names})
    return names


def available() -> bool:
    return bool(models())


def pick(prefer: str = "") -> str:
    """挑一个已下载的模型：优先 prefer，其次按「小/快」排序的常用中文模型。"""
    names = models()
    if not names:
        return ""
    if prefer and prefer in names:
        return prefer
    order = ("qwen2.5:0.5b", "qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:7b", "qwen2.5", "llama3.2:1b")
    for name in order:
        for n in names:
            if n == name or n.startswith(name):
                return n
    return names[0]
