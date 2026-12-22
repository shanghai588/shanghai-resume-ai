# -*- coding: utf-8 -*-
"""上海大学生 AI 简历智能分析求职助手 · 本地服务入口"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core import analyzer, chat as chatlib, config, jobs as joblib, llm, knowledge as K, parser as resume_parser

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="上海大学生 AI 简历智能分析求职助手", version="2.5.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_shell(request, call_next):
    """首页与静态资源不允许缓存：改完 CSS/JS 刷新即生效，不会被浏览器旧副本顶掉。"""
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp


class AnalyzeRequest(BaseModel):
    school: str = ""
    major: str = ""
    degree: str = "本科"
    target_role: str = ""
    target_industry: str = "互联网/软件开发"
    jd: str = ""
    resume: str = ""
    mode: str = "local"          # local | llm


class ChatRequest(BaseModel):
    message: str = ""
    history: list[dict] = []
    profile: dict = {}


class LLMConfigRequest(BaseModel):
    provider: str = "custom"
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    enabled: bool = True


@app.get("/api/health")
def health():
    return {"ok": True, "engine": "rule-v1", "llm": llm.is_enabled()}


@app.post("/api/resume/parse")
async def parse_resume(file: UploadFile = File(...)):
    """上传 PDF / DOCX / TXT / MD 简历，本地解析成纯文本。"""
    data = await file.read()
    try:
        return resume_parser.parse(file.filename or "", data)
    except resume_parser.ParseError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@app.get("/api/jobs")
def jobs():
    """上海专科（大专）岗位样本，用于岗位浏览与 JD 联动诊断。"""
    return joblib.list_jobs()


@app.get("/api/meta")
def meta():
    return {
        "industries": list(K.INDUSTRIES.keys()),
        "roles": list(K.ROLE_PRESETS.keys()),
        "market": K.MARKET_BASE,
        "llm": {"enabled": llm.is_enabled(), **{k: v for k, v in llm.config_public().items() if k != "providers"}},
    }


# ---------------------------------------------------------------- 大模型配置
@app.get("/api/llm/config")
def llm_config():
    return llm.config_public()


@app.post("/api/llm/config")
def save_llm_config(req: LLMConfigRequest):
    config.save(req.model_dump())
    data = llm.config_public()
    data["ok"] = True
    return data


@app.post("/api/llm/test")
def test_llm(req: LLMConfigRequest | None = None):
    if req is not None and (req.base_url or req.model or req.api_key):
        config.save(req.model_dump())   # 允许“先测后存”
    try:
        return llm.test_connection()
    except llm.LLMError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@app.post("/api/llm/review/stream")
def llm_review_stream(req: AnalyzeRequest):
    if not llm.is_enabled():
        return JSONResponse({"ok": False, "error": "未配置大模型"}, status_code=400)
    payload = req.model_dump()

    def gen():
        try:
            for piece in llm.stream_review(payload):
                data = piece if isinstance(piece, dict) else {"delta": piece}
                yield "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"
        except llm.LLMError as exc:
            yield "data: " + json.dumps({"error": str(exc)}, ensure_ascii=False) + "\n\n"
        except Exception as exc:  # 兜底，避免连接中断
            yield "data: " + json.dumps({"error": f"生成中断：{exc}"}, ensure_ascii=False) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat")
def chat(req: ChatRequest):
    """AI 求职对话：配了大模型走大模型，否则本地规则回答。"""
    if not req.message.strip():
        return JSONResponse({"ok": False, "error": "请输入问题"}, status_code=400)

    def gen():
        engine = "local"
        try:
            for piece, eng in chatlib.stream_chat(req.message, req.history, req.profile):
                engine = eng
                yield "data: " + json.dumps({"delta": piece}, ensure_ascii=False) + "\n\n"
        except Exception as exc:  # 兜底，避免前端一直转圈
            yield "data: " + json.dumps({"error": f"回答中断：{exc}"}, ensure_ascii=False) + "\n\n"
        yield "data: " + json.dumps({"done": True, "engine": engine}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- 诊断
@app.post("/api/analyze")
def analyze(req: AnalyzeRequest):
    if not req.resume.strip():
        return JSONResponse({"ok": False, "error": "请先粘贴简历内容或一段核心经历"}, status_code=400)
    payload = req.model_dump()
    report = analyzer.analyze(payload)
    report["ok"] = True
    report["llm_used"] = False
    if req.mode == "llm":
        if not llm.is_enabled():
            report["llm_note"] = "未配置大模型，已自动使用本地规则引擎。"
        else:
            try:
                report["llm_review"] = llm.review(payload)
                report["llm_used"] = True
            except llm.LLMError as exc:
                report["llm_note"] = f"大模型调用失败：{exc}。已降级为本地引擎。"
            except Exception as exc:
                report["llm_note"] = f"大模型调用失败（{type(exc).__name__}），已降级为本地引擎。"
    return report


@app.post("/api/report.md", response_class=PlainTextResponse)
def report_md(req: AnalyzeRequest):
    report = analyzer.analyze(req.model_dump())
    return PlainTextResponse(report["markdown"], media_type="text/markdown; charset=utf-8")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/version")
def version_info():
    """给前端/排查用：确认浏览器拿到的确实是这一版资源。"""
    css = STATIC_DIR / "css" / "style.css"
    js = STATIC_DIR / "js" / "app.js"
    mtimes = [p.stat().st_mtime for p in (css, js) if p.exists()]
    return {
        "version": "2.5.0",
        "css_bytes": css.stat().st_size if css.exists() else 0,
        "js_bytes": js.stat().st_size if js.exists() else 0,
        "build": int(max(mtimes)) if mtimes else 0,
    }


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _port_busy(port: int) -> bool:
    import socket

    with socket.socket() as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _pick_port(preferred: int) -> int:
    for port in (preferred, preferred + 1, preferred + 2, preferred + 3):
        if not _port_busy(port):
            return port
    return preferred


def _open_browser_later(url: str) -> None:
    import threading
    import time
    import webbrowser

    def run() -> None:
        for _ in range(40):                      # 最多等 20 秒，服务起来再开浏览器
            time.sleep(0.5)
            if not _port_busy(int(url.rsplit(":", 1)[1])):
                continue
            try:
                webbrowser.open(url)
            except Exception:
                pass
            return

    threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":
    import uvicorn

    want = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "127.0.0.1")
    deploy = os.getenv("DEPLOY") == "1"
    # 云部署：严格监听注入的 PORT 并绑定 0.0.0.0，不自动换端口、不弹浏览器
    port = want if deploy else _pick_port(want)
    if not deploy and port != want:
        print(f"  [!] 端口 {want} 已被占用（可能上次的服务还在跑），已自动改用 {port}")
    url = f"http://127.0.0.1:{port}"
    print("\n  上海大学生 AI 简历智能分析求职助手")
    print(f"  → {url}")
    print("  浏览器没自动打开的话，手动复制上面这行地址；按 Ctrl+C 停止服务\n")
    if not deploy and os.getenv("NO_BROWSER") != "1":
        _open_browser_later(url)
    try:
        uvicorn.run("app:app", host=host, port=port, reload=False)
    except KeyboardInterrupt:
        pass
    except Exception as exc:                     # 端口被占、依赖缺失等，给出中文提示
        print(f"\n  [X] 启动失败：{exc}")
        print("  排查：1) 是否执行过 pip install -r requirements.txt")
        print("        2) 8000 端口是否被其他程序占用（可先关掉再启动）")
        input("  按回车键关闭窗口...")

