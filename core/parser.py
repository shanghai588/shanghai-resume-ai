# -*- coding: utf-8 -*-
"""
简历文件解析：PDF / DOCX / TXT / Markdown → 纯文本

只做本地解析，不上传任何第三方服务；解析失败给出中文原因，方便用户自己处理。
"""
from __future__ import annotations

import io
import re
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024          # 单文件 10MB
MIN_PDF_CHARS = 60                    # 低于这个字数，基本是扫描件 / 图片型 PDF

ALLOWED = {
    ".pdf": "PDF",
    ".docx": "Word",
    ".txt": "纯文本",
    ".md": "Markdown",
    ".markdown": "Markdown",
}

LEGACY = {".doc": "老版 Word（.doc）", ".wps": "WPS 文字", ".pages": "Pages"}


class ParseError(Exception):
    """解析失败，message 直接展示给用户。"""


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def _parse_pdf(data: bytes) -> tuple[str, int, str]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:                       # 损坏、非 PDF
        raise ParseError(f"PDF 无法读取：{exc}") from exc
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ParseError("这个 PDF 设置了打开密码，请先解除密码再上传。") from exc

    pages = len(reader.pages)
    chunks: list[str] = []
    for page in reader.pages[:30]:                 # 简历一般 1-3 页，最多读 30 页
        try:
            chunks.append(page.extract_text() or "")
        except Exception:
            continue
    text = _clean("\n".join(chunks))
    warning = ""
    if len(text) < MIN_PDF_CHARS:
        warning = ("这份 PDF 几乎没有可提取的文字，可能是扫描件或图片导出的 PDF。"
                   "请改用 Word 导出 PDF，或直接把文字粘贴到下方输入框。")
    return text, pages, warning


def _parse_docx(data: bytes) -> tuple[str, int, str]:
    from docx import Document

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise ParseError(f"Word 文件无法读取：{exc}") from exc

    parts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = _clean("\n".join(parts))
    warning = "" if text else "Word 里没有读到文字，请确认内容不是纯图片。"
    return text, 0, warning


def _parse_text(data: bytes) -> tuple[str, int, str]:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            return _clean(data.decode(enc)), 0, ""
        except UnicodeDecodeError:
            continue
    raise ParseError("文本编码无法识别，请另存为 UTF-8 后重试。")


def _detect_degree(text: str) -> str:
    """从简历里猜学历，只做表单预填，用户可以改。"""
    head = text[:400]
    for key, value in (("博士", "博士"), ("硕士", "硕士"), ("研究生", "硕士"),
                       ("大专", "专科"), ("专科", "专科"), ("高职", "专科")):
        if key in head:
            return value
    if "本科" in head:
        return "本科"
    return ""


def parse(filename: str, data: bytes) -> dict:
    name = (filename or "").strip() or "未命名文件"
    ext = Path(name).suffix.lower()

    if not data:
        raise ParseError("文件是空的，请重新选择。")
    if len(data) > MAX_BYTES:
        raise ParseError(f"文件 {len(data) / 1024 / 1024:.1f}MB，超过 10MB 上限，请压缩后再传。")
    if ext in LEGACY:
        raise ParseError(f"暂不支持{LEGACY[ext]}，请另存为 .docx 或 PDF 再上传。")
    if ext not in ALLOWED:
        raise ParseError("只支持 PDF / DOCX / TXT / MD，其他格式请先转换。")

    if ext == ".pdf":
        text, pages, warning = _parse_pdf(data)
    elif ext == ".docx":
        text, pages, warning = _parse_docx(data)
    else:
        text, pages, warning = _parse_text(data)

    if not text:
        raise ParseError(warning or "没有从文件里读到文字，请换一个文件或直接粘贴。")

    return {
        "ok": True,
        "filename": name,
        "ext": ext.lstrip("."),
        "format": ALLOWED[ext],
        "chars": len(text),
        "pages": pages,
        "text": text,
        "hints": {"degree": _detect_degree(text)},
        "warning": warning,
    }
