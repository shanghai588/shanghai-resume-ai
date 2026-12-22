# -*- coding: utf-8 -*-
"""免密钥免费通道（Pollinations text）：纯 GET 文本接口 + 45 秒冷却排队。

chat/completions 端点目前存在服务端模型别名故障（返回 400 Invalid model），
而 `https://text.pollinations.ai/<prompt>` 纯文本端点可用，因此免密钥模式统一走这里。
匿名额度：同一网络 45 秒 1 次，本模块负责排队、冷却与友好报错。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STAMP_PATH = BASE_DIR / ".free_cooldown.json"

ENDPOINT = "https://text.pollinations.ai/"
MODEL = "openai"        # 显式指定模型别名，避免服务端默认别名失效
WINDOW = 45          # 匿名额度：45 秒 1 次
MAX_URL_LEN = 12000  # 控制 GET URL 长度，超长自动截断

_last_ok_at = 0.0


def _read_until() -> float:
    try:
        data = json.loads(STAMP_PATH.read_text(encoding="utf-8"))
        return float(data.get("until") or 0)
    except Exception:
        return 0.0


def _write_until(until: float) -> None:
    try:
        STAMP_PATH.write_text(json.dumps({"until": until}), encoding="utf-8")
    except Exception:
        pass


def mark(seconds: int = WINDOW) -> None:
    global _last_ok_at
    _last_ok_at = time.time()
    _write_until(_last_ok_at + max(1, seconds))


def remaining() -> int:
    """距离下一次可用还有多少秒（0 表示立即可用）。"""
    return max(0, int(round(_read_until() - time.time())))


def last_ok_ago() -> float:
    """距离上一次成功调用过了多少秒；从未成功返回一个很大的数。"""
    times = [_last_ok_at]
    try:
        times.append(float(json.loads(STAMP_PATH.read_text(encoding="utf-8")).get("ok_at") or 0))
    except Exception:
        pass
    best = max(times)
    return time.time() - best if best else 1e9


def _quote(prompt: str) -> str:
    text = prompt.strip()
    url = urllib.parse.quote(text, safe="")
    while len(url) > MAX_URL_LEN and len(text) > 300:
        text = text[: int(len(text) * 0.85)]
        url = urllib.parse.quote(text, safe="")
    if len(text) < len(prompt.strip()):
        text += "\n（原文过长，已截断）"
        url = urllib.parse.quote(text, safe="")
    return url


def _friendly(code: int, body: str) -> str:
    wait = None
    m = re.search(r"wait\s+(\d+)\s*second", body, re.I) or re.search(r"(\d+)\s*秒", body)
    if m:
        wait = int(m.group(1))
    if code == 402 or "FREE_LIMIT" in body or "Free limit reached" in body:
        if wait:
            mark(wait)
            return f"免费通道排队中：约 {wait} 秒后可再生成一次。稍后点「重新生成」即可，或在模型设置里换成自己的 Key（智谱 glm-4-flash 免费额度）不限速。"
        return "免费通道排队中：每 45 秒只能生成一次，稍后重试即可。"
    if code == 429:
        return "免费通道限流（429）：请等 1 分钟再试。"
    brief = " ".join(body.split())[:200]
    return f"免费通道返回 {code}：{brief}"


def ask(prompt: str, *, wait: int = 75, on_wait=None, timeout: int = 120) -> str:
    """向免费通道要一段文本；需要排队时按秒等待，on_wait(剩余秒) 用于向前端推送进度。"""
    rem = remaining()
    if rem > wait:
        raise FreeBusy(f"免费通道还在冷却，约 {rem} 秒后可再生成一次。")
    while rem > 0:
        if on_wait:
            try:
                on_wait(rem)
            except Exception:
                pass
        time.sleep(min(3, rem))
        rem = remaining()

    url = ENDPOINT + _quote(prompt) + "?model=" + MODEL
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ShanghaiResumeAI/2.5"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "ignore").strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")
        raise FreeBusy(_friendly(exc.code, detail)) from exc
    except urllib.error.URLError as exc:
        raise FreeBusy(f"免费通道连接失败：{exc.reason}。请检查网络后重试。") from exc
    except Exception as exc:
        raise FreeBusy(f"免费通道请求失败：{exc}") from exc

    if not body:
        raise FreeBusy("免费通道返回空内容，请稍后重试。")
    if body.startswith("{") and '"success": false' in body.replace("\n", ""):
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:
            msg = body[:160]
        code = 402 if "limit" in msg.lower() else 400
        raise FreeBusy(_friendly(code, msg))
    mark()
    try:  # 记录成功时间，供「测试连接」缓存复用
        STAMP_PATH.write_text(json.dumps({"until": _read_until(), "ok_at": time.time()}), encoding="utf-8")
    except Exception:
        pass
    return body


class FreeBusy(RuntimeError):
    """免费通道忙 / 冷却中。"""
