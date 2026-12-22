# -*- coding: utf-8 -*-
"""大模型深度点评：OpenAI 兼容接口，支持非流式与流式（SSE）"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import config, free_channel

SYSTEM_PROMPT = """你是上海一家互联网公司的招聘主管，每年看 800 多份应届生简历，说话直、不绕弯。现在你要当面点评一位上海高校学生的简历。

【怎么说】
- 像跟学弟学妹喝咖啡聊天那样自然。不要用 ## 大标题，不要写"优势/劣势/考察点"这种列表头。
- 一段话讲一件事，句子短一点，别堆排比，别用"赋能/闭环/抓手"这种词。
- 先聊感受，再聊问题，最后给怎么改。可以用"说实话""我一般会""坦白讲"这种口语。

【要聊的事】
1. 第一眼印象（三四句话：这简历像不像能进一面的人，别打分）
2. 最扎眼的硬伤（只挑 1-2 个最致命的，别列 3 条凑数）
3. 挑简历里最弱的一段经历，告诉学生原来怎么写 → 改成什么样（用箭头连起来讲）
4. 真实面试会问的问题（抛 2 个，直接问就行，不用写"考察点"）

【硬规矩】
- 上海应届生平均月薪 12317 元、本科岗位占 69.7%、岗位占全国 12.47%，这些数据用到一处就行，别反复念。
- 数字不知道就写【待核实】，不许编。
- 总长度 800 字以内。"""


class LLMError(RuntimeError):
    pass


def is_enabled() -> bool:
    return config.active() is not None


def config_public() -> dict:
    return config.public()


def _user_text(payload: dict) -> str:
    return (
        f"【个人背景】学校：{payload.get('school') or '未填写'}；专业：{payload.get('major') or '未填写'}；"
        f"学历：{payload.get('degree') or '本科'}；目标岗位：{payload.get('target_role')}；"
        f"目标行业：{payload.get('target_industry')}\n\n"
        f"【目标岗位 JD】\n{payload.get('jd') or '（未提供，按目标岗位通用要求判断）'}\n\n"
        f"【原始简历】\n{payload.get('resume')}"
    )


def _payload(payload: dict, stream: bool = False) -> tuple[dict, dict]:
    cfg = config.active()
    if not cfg:
        raise LLMError("未配置大模型：请先在「模型设置」里填写 Base URL、模型名与 API Key。")
    user = _user_text(payload)
    body = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
        "temperature": 0.7,
        "stream": stream,
    }
    return cfg, {"body": body, "headers": headers_for(cfg)}


def headers_for(cfg: dict) -> dict:
    """免密钥服务商不发 Authorization，避免空 Bearer 被服务端拒绝。"""
    h = {"Content-Type": "application/json"}
    key = (cfg.get("api_key") or "").strip()
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


def _request(cfg: dict, body: dict, headers: dict, timeout: int = 90, retries: int = 1):
    """免费通道偶发 429/5xx，自动重试一次再报错。"""
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers)
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:400]
            last = LLMError(_friendly(exc.code, detail))
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.6)
                continue
            raise last from exc
        except urllib.error.URLError as exc:
            last = LLMError(f"连接失败：{exc.reason}。请检查 Base URL 与网络。")
            if attempt < retries:
                time.sleep(1.6)
                continue
            raise last from exc
        except Exception as exc:
            raise LLMError(f"请求失败：{exc}") from exc
    raise last or LLMError("请求失败")


def _flatten(messages: list[dict]) -> str:
    """把 OpenAI 消息数组拼成一段纯文本，供免费文本端点使用。"""
    parts = []
    for m in messages:
        tag = {"system": "系统设定", "user": "用户", "assistant": "助手"}.get(m.get("role"), "用户")
        parts.append(f"【{tag}】\n{(m.get('content') or '').strip()}")
    return "\n\n".join(parts)


def _once(messages: list[dict], temperature: float = 0.6, wait: int = 0) -> str:
    """非流式拉一次完整回答，用于不支持 SSE 的免费通道。wait=0 表示不排队、冷却中直接报忙。"""
    cfg = config.active()
    if not cfg:
        raise LLMError("未配置大模型：请先在「模型设置」里选择免密钥免费模型或填写 API Key。")
    if cfg.get("provider") == "free":
        try:
            return free_channel.ask(_flatten(messages), wait=wait)
        except free_channel.FreeBusy as exc:
            raise LLMError(str(exc)) from exc
    body = {"model": cfg["model"], "messages": messages, "temperature": temperature, "stream": False}
    resp = _request(cfg, body, headers_for(cfg))
    try:
        data = json.loads(resp.read().decode("utf-8"))
    finally:
        resp.close()
    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except Exception as exc:
        raise LLMError("返回格式异常，请确认接口兼容 OpenAI Chat Completions。") from exc


def _chunks(text: str, size: int = 24):
    for i in range(0, len(text), size):
        yield text[i:i + size]
        time.sleep(0.012)


def _brief(text: str) -> str:
    try:
        data = json.loads(text)
        err = data.get("error") or {}
        return err.get("message") or str(data)[:200]
    except Exception:
        return text.replace("\n", " ")[:200]


def _friendly(code: int, detail: str) -> str:
    """把免费通道的限流/余额提示翻成人话。"""
    msg = _brief(detail)
    if "Free limit reached" in msg or (code == 402 and "limit" in msg.lower()):
        import re
        sec = re.search(r"(\d+)\s*s", msg)
        wait = sec.group(1) if sec else "45"
        return (f"免费通道排队中：同一网络每 45 秒只能调用一次，约 {wait} 秒后可重试。"
                "想连续使用可在「模型设置」换成智谱 GLM（glm-4-flash，免费额度）。")
    if code == 401 and not msg:
        return "接口返回 401：Key 无效或未填写。"
    return f"接口返回 {code}：{msg}"


def test_connection() -> dict:
    cfg = config.active()
    if not cfg:
        raise LLMError("配置不完整：Base URL / 模型名 / API Key 都需要填写。")
    if cfg.get("provider") == "free":
        # 10 分钟内成功过就直接复用结果，避免刚测完又占掉一次 45 秒额度
        if free_channel.last_ok_ago() < 600:
            return {"ok": True, "latency_ms": 0, "reply": "刚刚已验证可用",
                    "model": cfg["model"], "cached": True,
                    "note": f"免费通道每 45 秒 1 次，当前冷却 {free_channel.remaining()} 秒。"}
        started = time.time()
        try:
            reply = free_channel.ask("只回复四个字：连接成功", wait=80)
        except free_channel.FreeBusy as exc:
            raise LLMError(str(exc)) from exc
        flat = " ".join(reply.split())
        return {"ok": True, "latency_ms": int((time.time() - started) * 1000),
                "reply": (flat[:36] + "…") if len(flat) > 36 else flat,
                "model": cfg["model"], "cached": False,
                "note": "免费通道每 45 秒 1 次，已自动进入冷却。"}
    body = {
        "model": cfg["model"],
        "messages": [{"role": "user", "content": "只回复四个字：连接成功"}],
        "temperature": 0,
        "stream": False,
    }
    headers = headers_for(cfg)
    started = time.time()
    resp = _request(cfg, body, headers, timeout=30)
    try:
        data = json.loads(resp.read().decode("utf-8"))
        reply = (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
    finally:
        resp.close()
    flat = " ".join(reply.split())
    return {
        "ok": True,
        "latency_ms": int((time.time() - started) * 1000),
        "reply": (flat[:36] + "…") if len(flat) > 36 else flat,
        "model": cfg["model"],
    }


def review(payload: dict) -> str:
    cfg = config.active()
    if not cfg:
        raise LLMError("未配置大模型：请先在「模型设置」里选择免密钥免费模型或填写 API Key。")
    if cfg.get("provider") == "free":
        prompt = SYSTEM_PROMPT + "\n\n" + _user_text(payload)
        try:
            return free_channel.ask(prompt, wait=75)
        except free_channel.FreeBusy as exc:
            raise LLMError(str(exc)) from exc
    cfg, req = _payload(payload, stream=False)
    resp = _request(cfg, req["body"], req["headers"])
    try:
        data = json.loads(resp.read().decode("utf-8"))
    finally:
        resp.close()
    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except Exception as exc:
        raise LLMError("返回格式异常，请确认接口兼容 OpenAI Chat Completions。") from exc


def stream_messages(messages: list[dict], temperature: float = 0.6):
    """通用对话流式：传入 OpenAI 格式 messages，逐段产出文本。"""
    cfg = config.active()
    if not cfg:
        raise LLMError("未配置大模型：请先在「模型设置」里选择免密钥免费模型或填写 API Key。")
    if cfg.get("provider") == "free":
        for piece in _chunks(_once(messages, temperature)):
            yield piece
        return
    body = {"model": cfg["model"], "messages": messages, "temperature": temperature, "stream": True}
    resp = _request(cfg, body, headers_for(cfg))
    try:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            piece = (choices[0].get("delta") or {}).get("content") or ""
            if piece:
                yield piece
    finally:
        resp.close()


def stream_review(payload: dict):
    """逐段产出文本，供 SSE 使用。"""
    cfg, req = _payload(payload, stream=True)
    if cfg.get("provider") == "free":
        rem = free_channel.remaining()
        while rem > 0:            # 免费通道 45 秒 1 次，先把排队进度推给前端
            yield {"status": f"免费通道排队中，约 {rem} 秒后开始生成…"}
            time.sleep(min(3, rem))
            rem = free_channel.remaining()
        yield {"status": "已进入生成，通常 10–30 秒出结果…"}
        for piece in _chunks(review(payload)):
            yield piece
        return
    resp = _request(cfg, req["body"], req["headers"])
    try:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            piece = delta.get("content") or ""
            if piece:
                yield piece
    finally:
        resp.close()
