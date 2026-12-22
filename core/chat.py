# -*- coding: utf-8 -*-
"""AI 求职对话：大模型优先，未配置时用本地规则回答，保证离线也能问。"""
from __future__ import annotations

import re

from . import jobs as joblib
from . import knowledge as K
from . import llm


CHAT_SYSTEM_PROMPT = """你是一位长期服务上海校招的资深 HR / 猎头顾问，正在和一位上海高校学生对话。
风格：直接、具体、不灌鸡汤，先给结论再给理由；每次回答控制在 300 字以内，必要时用短列表。
你熟悉猎聘 2026 届上海数据：上海应届岗位占全国 12.47%，应届平均招聘月薪 12317 元，本科岗位占 69.70%，
高薪集中在金融、互联网核心岗与生物医药；大专可投的岗位多在运维、网络、数据中心、电商运营与新能源现场岗。

回答原则：
1. 只基于用户提供的背景与下面的系统上下文回答，信息不足就直说需要什么。
2. 绝不编造经历、公司、薪资；估算要标注“估算/待核实”。
3. 涉及钱和录取概率时给区间与依据，不做保证性承诺。
4. 用户问岗位时，优先引用上下文里的真实样本岗位（含薪资与区域）。
5. 中文回答，可用 Markdown 短列表。"""


def _fmt_job(j: dict) -> str:
    return f"{j['title']}（{j['district']}，{j['salary']}，{j['exp']}，要求{j['edu']}）"


def job_lines(keyword: str = "", limit: int = 4) -> list[str]:
    items = joblib.JOBS
    if keyword:
        kw = keyword.lower()
        hit = [j for j in items if kw in (j["title"] + j["industry"] + " ".join(j["tags"])).lower()]
        items = hit or items
    items = sorted(items, key=lambda j: -(j["salary_min"] + j["salary_max"]))
    return [_fmt_job(j) for j in items[:limit]]


def build_context(profile: dict | None) -> str:
    p = profile or {}
    parts = [
        "【当前用户】",
        f"学校：{p.get('school') or '未填写'}；专业：{p.get('major') or '未填写'}；"
        f"学历：{p.get('degree') or '未填写'}；目标岗位：{p.get('role') or '未填写'}；"
        f"目标行业：{p.get('industry') or '未填写'}。",
    ]
    if p.get("resume"):
        parts.append("【简历节选】\n" + str(p["resume"])[:1200])
    if p.get("jd"):
        parts.append("【目标 JD 节选】\n" + str(p["jd"])[:800])
    report = p.get("report") or {}
    if report:
        flaws = report.get("flaws") or []
        parts.append(
            "【系统诊断结果】\n"
            f"匹配度 {report.get('score')} 分（{report.get('percentile') or '—'}）；"
            f"主要硬伤：{'；'.join(map(str, flaws[:5])) or '暂无'}"
        )
    parts.append("【上海岗位样本（大专可投）】\n" + "\n".join("- " + x for x in job_lines("", 6)))
    parts.append(
        f"【上海市场基准】应届岗位占全国 {K.MARKET_BASE['job_share']}%；"
        f"平均招聘月薪 {K.MARKET_BASE['avg_salary']} 元；本科岗位占 {K.MARKET_BASE['bachelor_ratio']}%。"
    )
    return "\n".join(parts)


def _wants(text: str, *words: str) -> bool:
    return any(w in text for w in words)


def local_reply(message: str, profile: dict | None = None) -> str:
    """无大模型时的本地回答：规则命中 + 真实岗位样本，避免答非所问。"""
    msg = (message or "").strip()
    p = profile or {}
    if not msg:
        return "想聊哪块？可以问我：上海有哪些大专可投的岗位、这份简历最大的问题、面试怎么准备。"

    if _wants(msg, "岗位", "职位", "招聘", "投什么", "求职方向", "网络", "运维", "电商", "数据中心"):
        kw = ""
        for w in ("网络", "数通", "运维", "数据中心", "电商", "半导体", "新能源", "安全"):
            if w in msg:
                kw = w
                break
        lines = job_lines(kw, 4)
        title = f"和你问的「{kw}」相关，上海这边大专可投的样本岗位有：" if kw else "上海这边大专可投的样本岗位，按薪资排序："
        return (
            title + "\n"
            + "\n".join(f"- {x}" for x in lines)
            + "\n\n投递建议：优先选写清「大专」且技能对得上的，简历里把对应关键词（设备型号、协议、工具）顶到最前面。"
        )

    if _wants(msg, "薪资", "工资", "多少钱", "行情", "月薪", "待遇"):
        return (
            f"上海 2026 届的基准是：应届平均招聘月薪约 {K.MARKET_BASE['avg_salary']} 元，"
            f"上海岗位占全国 {K.MARKET_BASE['job_share']}%，本科岗占 {K.MARKET_BASE['bachelor_ratio']}%，竞争很挤。\n"
            "大专可投的岗位里，运维/网络普遍 8–18k，数据中心电气与 IDC 网络能到 14–20k，电商运营 6–15k；"
            "郊区与驻场岗给得更高，代价是通勤和轮值。"
        )

    if _wants(msg, "简历", "硬伤", "怎么改", "优化", "诊断"):
        report = p.get("report") or {}
        flaws = report.get("flaws") or []
        if flaws:
            top = "\n".join(f"- {f}" for f in flaws[:3])
            return (
                f"你这份简历当前 {report.get('score')} 分（{report.get('percentile') or '—'}），最该先改这三处：\n"
                f"{top}\n\n改法：每条经历补「做了什么 → 怎么做 → 结果数字」，没有数字就用【待核实】占位，别硬编。"
            )
        return (
            "先把简历按这个顺序自查：\n"
            "1. 每条经历有没有结果数字（数量、比例、时长、覆盖范围）；\n"
            "2. 有没有写清工具与规模（哪台设备、多少台终端、多大流量）；\n"
            "3. 学生气表述（参与、协助、负责）换成动作 + 结果。\n"
            "把简历粘到左边表单，我可以直接按上海校招标准打分并逐条重写。"
        )

    if _wants(msg, "面试", "自我介绍", "怎么答", "问题"):
        role = p.get("role") or "目标岗位"
        return (
            f"围绕{role}，上海企业高频会问这三类：\n"
            "1. 项目/实习里你具体解决了什么故障或问题，怎么定位的？\n"
            "2. 给你一个没做过的场景（新设备、新系统），你怎么在三天内上手？\n"
            "3. 为什么留在上海、能不能接受驻场/轮值/出差？\n"
            "答法用 STAR：一句话背景、你的任务、你做的三步动作、可核实的量化结果。"
        )

    if _wants(msg, "大专", "专科", "学历", "专升本"):
        return (
            "大专在上海校招里不是死路，但岗位集中在运维、网络、数据中心、电商运营和新能源现场岗。"
            "企业更看证书（HCIA/HCIP、电工证）和能不能上手；简历里把「能独立处理什么」写清楚，比写学历更有用。"
            "想走开发，基本要专升本或先做实施/测试再转。"
        )

    return (
        "这个问题我可以说得更准，如果补一句背景会更好。\n"
        "现在能直接答的有四类：上海大专可投的岗位与薪资、简历硬伤怎么改、面试怎么准备、上海行情基准。\n"
        "配好大模型后（右上角「模型设置」），我可以结合你的简历做更细的追问式辅导。"
    )


def _chat_payload(message: str, history: list[dict], context: str) -> dict:
    messages = [{"role": "system", "content": CHAT_SYSTEM_PROMPT + "\n\n" + context}]
    for h in (history or [])[-6:]:
        role = "assistant" if h.get("role") == "assistant" else "user"
        content = str(h.get("content") or "")[:2000]
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})
    return {"messages": messages}


def stream_chat(message: str, history: list[dict] | None, profile: dict | None):
    """产出 (片段, 引擎)。未配置大模型时按标点切块模拟打字。"""
    context = build_context(profile)
    if llm.is_enabled():
        try:
            payload = _chat_payload(message, history or [], context)
            for piece in llm.stream_messages(payload["messages"]):
                yield piece, "llm"
            return
        except llm.LLMError:
            pass  # 落到本地
    text = local_reply(message, profile)
    for chunk in re.findall(r"[^\n]{1,12}\n?|\n", text):
        yield chunk, "local"
