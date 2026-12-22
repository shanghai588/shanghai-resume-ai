# -*- coding: utf-8 -*-
"""大模型配置：本地文件持久化 + 环境变量兜底"""
from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"

PROVIDERS = [
    {
        "id": "zhipu", "name": "智谱 GLM（可免费）",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "hint": "open.bigmodel.cn 注册即可领免费额度：glm-4-flash 完全免费、不限次数；想要更好效果可改填 glm-4-plus。",
    },
]

_DEFAULT = {"provider": "zhipu", "base_url": "https://open.bigmodel.cn/api/paas/v4", "model": "glm-4-flash", "api_key": "", "enabled": True}

LOCAL_BASE = "http://127.0.0.1:11434/v1"


def _local_pick() -> str:
    try:
        from . import local_llm
        return local_llm.pick()
    except Exception:
        return ""



def load() -> dict:
    data = dict(_DEFAULT)
    if CONFIG_PATH.exists():
        try:
            data.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    # 环境变量兜底（适合服务器部署）
    data["base_url"] = data.get("base_url") or os.getenv("LLM_BASE_URL", "")
    data["model"] = data.get("model") or os.getenv("LLM_MODEL", "")
    data["api_key"] = data.get("api_key") or os.getenv("LLM_API_KEY", "")
    return data


def save(data: dict) -> dict:
    cur = load()
    for k in ("provider", "base_url", "model", "api_key", "enabled"):
        if k in data and data[k] is not None:
            if k in ("api_key", "base_url", "model") and str(data[k]).strip() == "":
                continue  # 空值表示沿用旧配置
            cur[k] = data[k]
    if cur.get("provider") in KEYLESS_PROVIDERS:
        cur["api_key"] = ""   # 免密钥通道不保留任何 Key，避免把旧 Key 发给第三方
    CONFIG_PATH.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur


KEYLESS_PROVIDERS = {"free", "local"}


def keyless(cfg: dict | None = None) -> bool:
    """免密钥服务商：不需要 api_key 也算配置完成。"""
    cfg = cfg if cfg is not None else load()
    return (cfg.get("provider") or "") in KEYLESS_PROVIDERS


def active() -> dict | None:
    cfg = load()
    if not cfg.get("enabled", True):
        return None
    has_cred = bool(cfg.get("api_key")) or keyless(cfg)
    if cfg.get("base_url") and cfg.get("model") and has_cred:
        return cfg
    return None


def mask(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}****{key[-4:]}"


def public() -> dict:
    cfg = load()
    cooldown = 0
    return {
        "provider": cfg.get("provider", "zhipu"),
        "base_url": cfg.get("base_url", ""),
        "model": cfg.get("model", ""),
        "api_key_masked": mask(cfg.get("api_key", "")),
        "has_key": bool(cfg.get("api_key")),
        "keyless": False,
        "cooldown": cooldown,
        "local_available": False,
        "local_models": [],
        "provider_name": next((p["name"] for p in PROVIDERS if p["id"] == cfg.get("provider")), ""),
        "enabled": bool(cfg.get("enabled", True)),
        "ready": active() is not None,
        "providers": PROVIDERS,
        "config_path": str(CONFIG_PATH),
    }
