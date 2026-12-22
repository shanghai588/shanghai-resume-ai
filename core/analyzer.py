# -*- coding: utf-8 -*-
"""简历诊断引擎：解析 → 打分 → 诊断 → 经历重塑 → 面试预测"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from . import knowledge as K

# ------------------------------------------------------------------ 基础工具
BULLET_CHARS = "•·●○▪-—*–>、 "
SECTION_KEYS = {
    "education": ["教育背景", "教育经历", "学习经历", "教育"],
    "internship": ["实习经历", "工作经历", "实习经验", "工作履历", "实习", "工作"],
    "project": ["项目经历", "项目经验", "科研经历", "项目"],
    "campus": ["校园经历", "学生工作", "社团经历", "社会实践", "校园活动", "校园"],
    "skill": ["专业技能", "技能证书", "技能", "证书"],
    "award": ["荣誉奖项", "获奖情况", "荣誉", "奖项", "奖学金"],
    "summary": ["自我评价", "个人总结", "自我介绍", "求职意向"],
}
SECTION_LABEL = {
    "education": "教育背景", "internship": "实习/工作经历", "project": "项目经历",
    "campus": "校园经历", "skill": "技能证书", "award": "荣誉奖项", "summary": "自我评价",
}


def _norm(text: str) -> str:
    return (text or "").replace("\u3000", " ").replace("\r\n", "\n").replace("\r", "\n")


def _clean_line(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^[•·●○▪\-–—*>、\s]+", "", s)
    s = re.sub(r"^\d{1,2}[.、)）](?=[^\d])", "", s)
    return s.strip()


def _is_heading(line: str) -> str | None:
    s = _clean_line(line)
    core = re.sub(r"[\s:：|｜\-—【】\[\]（）()]", "", s)
    if not core or len(core) > 12:
        return None
    if s.endswith(("。", "；", ";", "，", ",")):
        return None
    for sec, keys in SECTION_KEYS.items():
        if any(core == k or core.startswith(k) for k in keys):
            return sec
    return None


def _is_context(line: str) -> bool:
    s = _clean_line(line)
    if len(s) > 40 or s.endswith(("。", "；", ";")):
        return False
    has_time = bool(re.search(r"(19|20)\d{2}\s*[./年\-]\s*\d{1,2}", s))
    has_org = bool(re.search(r"(公司|集团|科技|银行|证券|事务所|研究院|实验室|大学|学院|中心|工作室|团队|项目)", s))
    return bool(has_time or has_org)


def parse_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {k: [] for k in SECTION_KEYS}
    current = "raw"
    sections["raw"] = []
    for line in _norm(text).split("\n"):
        if not line.strip():
            continue
        sec = _is_heading(line)
        if sec:
            current = sec
            continue
        sections[current].append(line.strip())
    if not any(sections[k] for k in SECTION_KEYS) and sections["raw"]:
        sections["project"] = sections["raw"]
    return sections


def extract_bullets(sections: dict[str, list[str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for sec in ("internship", "project", "campus"):
        ctx = ""
        for line in sections.get(sec, []):
            s = _clean_line(line)
            if len(s) < 8:
                if _is_context(line):
                    ctx = s
                continue
            if _is_context(s) and not re.search(r"(负责|通过|完成|搭建|优化|提升|参与|协助)", s):
                ctx = s
                continue
            out.append({"section": sec, "text": s, "context": ctx})
            ctx = ctx  # 同一段内沿用
    if not out:
        out = [{"section": "raw", "text": _clean_line(l), "context": ""}
               for l in sections.get("raw", []) if len(_clean_line(l)) >= 12]
    return out


# ------------------------------------------------------------------ 信号识别
ALIAS_MAP = {n: [n.lower()] + [a.lower() for a in al] for n, al, _ in K.SKILL_LEXICON}


def _hit(name: str, low: str) -> bool:
    return any(a in low for a in ALIAS_MAP.get(name, [name.lower()]))


def detect_keywords(text: str) -> list[tuple[str, str]]:
    low = text.lower()
    hits = []
    for name, aliases, cat in K.SKILL_LEXICON:
        if any(a.lower() in low for a in [name] + aliases):
            hits.append((name, cat))
    # 去重保序
    seen, uniq = set(), []
    for n, c in hits:
        if n not in seen:
            seen.add(n)
            uniq.append((n, c))
    return uniq


def jd_requirements(jd: str, role: str, industry: str) -> dict[str, list[str]]:
    low = (jd or "").lower()
    must, nice = [], []
    if low.strip():
        for line in re.split(r"[\n。；;]", jd):
            names_line = [n for n, a, _ in K.SKILL_LEXICON if any(x.lower() in line.lower() for x in [n] + a)]
            strong = any(k in line for k in ("熟悉", "掌握", "精通", "必备", "要求", "具备", "熟练"))
            for n in names_line:
                if strong and n not in must:
                    must.append(n)
                elif n not in nice and n not in must:
                    nice.append(n)
    preset = []
    for key, als in K.ROLE_ALIASES.items():
        if any(a in (role or "").lower() for a in als + [key]):
            preset += K.ROLE_PRESETS.get(key, [])
    preset += K.INDUSTRIES.get(industry, {}).get("keywords", [])
    for p in preset:
        if p not in must and p not in nice:
            nice.append(p)
    return {"must": must[:14], "nice": nice[:22]}


def analyze_signals(text: str, bullets: list[dict], sections: dict) -> dict[str, Any]:
    low = text.lower()
    quant_hits = re.findall(K.QUANT_PATTERN, text)
    numbered = [b for b in bullets if re.search(K.QUANT_PATTERN, b["text"])]
    weak_hits = [w for w in K.WEAK_PHRASES if w in text]
    strong_hits = [v for v in K.STRONG_VERBS if v in text]

    star_scores, star_detail = [], []
    for b in bullets:
        t = b["text"]
        elems = 0
        if b.get("context") or re.search(r"(期间|面对|背景|当时|在.*中)", t):
            elems += 1
        if re.search(r"(负责|目标|任务|需求|要求|为了|独立|主导|承接)", t):
            elems += 1
        if re.search(r"(通过|使用|采用|搭建|设计|开发|组织|分析|优化|编写|推动|执行|制定|调研|测试|建模|实现|策划|复盘|协调)", t):
            elems += 1
        has_result = bool(re.search(r"(提升|增长|降低|减少|节省|完成|达成|获得|上线|交付|覆盖|转化|排名|通过率|零|成功|超额)", t))
        has_num = bool(re.search(K.QUANT_PATTERN, t))
        if has_result:
            elems += 1 if has_num else 0.6
        star_scores.append(min(4.0, elems))
        star_detail.append(round(min(4.0, elems), 2))

    phone = bool(re.search(r"1[3-9]\d{9}", text))
    email = bool(re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+\.[A-Za-z]{2,}", text))
    # 校招邮箱建议用学校邮箱或实名邮箱；出现明显测试邮箱给提示
    suspicious_email = bool(re.search(r"(qq\.com|163\.com|gmail\.com|outlook\.com)", text, re.IGNORECASE))

    # 时间一致性：教育/实习起止时间是否矛盾
    time_issues = []
    for m in re.finditer(r"((?:19|20)\d{2})\s*[./年\-]\s*(\d{1,2})?\s*[-—~至]\s*((?:19|20)\d{2})\s*[./年\-]\s*(\d{1,2})?", text):
        y1, m1, y2, m2 = m.groups()
        y1, y2 = int(y1), int(y2)
        m1 = int(m1) if m1 else 1
        m2 = int(m2) if m2 else 6
        if (y1, m1) > (y2, m2):
            time_issues.append(f"{y1}.{m1} → {y2}.{m2}")

    checks = [
        phone or email,
        bool(sections.get("education")),
        bool(sections.get("skill")),
        bool(sections.get("internship") or sections.get("project") or sections.get("campus")),
        bool(sections.get("award")) or ("证书" in text) or ("CET" in text.upper()),
        ("求职意向" in text) or ("应聘" in text) or ("目标岗位" in text) or ("期望岗位" in text),
        bool(sections.get("summary")),
        len(bullets) >= 4,
    ]
    char_len = len(re.sub(r"\s", "", text))
    longest = max((len(re.sub(r"\s", "", b["text"])) for b in bullets), default=0)

    # 院校档位
    school_mention = next((s for s in K.SCHOOL_TIERS["top"] if s in text), "")
    school_local = next((s for s in K.SCHOOL_TIERS["local_vocational"] if s in text), "")

    return {
        "char_len": char_len,
        "quant_total": len(quant_hits),
        "quant_ratio": round(len(numbered) / max(1, len(bullets)), 3),
        "quantified_bullets": len(numbered),
        "bullet_count": len(bullets),
        "weak_phrases": weak_hits,
        "strong_verbs": strong_hits,
        "star_scores": star_scores,
        "star_avg": round(sum(star_scores) / max(1, len(star_scores)), 2),
        "complete_checks": checks,
        "longest_bullet": longest,
        "shanghai_exp": any(w in text for w in K.SHANGHAI_WORDS),
        "skills": [n for n, _ in detect_keywords(text)],
        "phone": phone,
        "email": email,
        "suspicious_email": suspicious_email,
        "time_issues": time_issues,
        "school_top": school_mention,
        "school_local": school_local,
    }


# ------------------------------------------------------------------ 评分
def _ratio_score(ratio: float) -> float:
    if ratio <= 0:
        return 26.0
    return min(100.0, 26 + ratio * 105)


def score_resume(sig: dict, kw: dict, coverage: dict[str, float]) -> tuple[int, list[dict]]:
    must_cov, nice_cov = coverage["must"], coverage["nice"]
    kw_score = 100 * (0.75 * must_cov + 0.25 * nice_cov) if (must_cov or nice_cov) else 60.0

    quant_score = _ratio_score(sig["quant_ratio"])
    if sig["quant_total"] >= 10:
        quant_score = min(100.0, quant_score + 6)

    star_score = sig["star_avg"] / 4 * 100
    if sig["star_scores"] and max(sig["star_scores"]) < 4:
        star_score -= 6

    weak_n, strong_n = len(sig["weak_phrases"]), len(sig["strong_verbs"])
    total_v = max(1, weak_n + strong_n)
    verb_score = 40 + 55 * (strong_n / total_v)
    if "参与" in sig["weak_phrases"] or "协助" in sig["weak_phrases"]:
        verb_score -= 6

    complete_score = sum(1 for c in sig["complete_checks"] if c) / len(sig["complete_checks"]) * 100

    layout = 100.0
    n, L = sig["bullet_count"], sig["char_len"]
    if L < 400:
        layout -= 35
    elif L < 600:
        layout -= 18
    elif L > 3200:
        layout -= 25
    elif L > 2200:
        layout -= 10
    if n < 4:
        layout -= 20
    elif n > 26:
        layout -= 12
    if sig["longest_bullet"] > 120:
        layout -= 10
    layout = max(30.0, layout)

    dims = [
        {"key": "keyword", "name": "岗位关键词匹配", "weight": 30, "score": round(max(0, min(100, kw_score)))},
        {"key": "quant", "name": "成果量化度", "weight": 20, "score": round(max(0, min(100, quant_score)))},
        {"key": "star", "name": "STAR 结构完整", "weight": 18, "score": round(max(0, min(100, star_score)))},
        {"key": "verb", "name": "表达力度", "weight": 12, "score": round(max(0, min(100, verb_score)))},
        {"key": "complete", "name": "信息完整度", "weight": 10, "score": round(max(0, complete_score))},
        {"key": "layout", "name": "排版可读性", "weight": 10, "score": round(layout)},
    ]
    overall = round(sum(d["score"] * d["weight"] for d in dims) / 100)
    return overall, dims


def percentile_of(score: int) -> dict[str, str]:
    table = [
        (88, "前 10%", "可直接冲头部公司核心岗，重点补面试表达"),
        (80, "前 20%", "具备竞争力，缺的是精准投递与差异化亮点"),
        (72, "前 35%", "高于上海应届生中位，仍有明显可优化空间"),
        (64, "中位区间", "过初筛靠运气，必须重写经历与关键词"),
        (55, "中下区间", "当前版本大概率止步 HR 初筛"),
        (0, "后 30%", "建议按报告逐条重写后再投递"),
    ]
    for th, label, desc in table:
        if score >= th:
            return {"label": label, "desc": desc}
    return {"label": "后 30%", "desc": ""}


# ------------------------------------------------------------------ 诊断文本
def build_diagnosis(sig, kw, coverage, dims, profile, sections) -> dict[str, Any]:
    strengths, flaws, extra = [], [], []
    text = "\n".join(line for key, lines in sections.items() for line in lines)
    must_hit = coverage["must_hit"]
    must_all = coverage["must_all"]

    if must_all and coverage["must"] >= 0.6:
        strengths.append({
            "title": f"岗位关键词命中 {len(must_hit)}/{len(must_all)}",
            "detail": "JD 里的硬性技能大部分能在简历中找到对应证据，机器初筛（ATS）通过率较高。",
            "evidence": "命中：" + "、".join(must_hit[:6]),
        })
    if sig["quant_ratio"] >= 0.5:
        strengths.append({
            "title": f"{int(sig['quant_ratio']*100)}% 的经历条目带数字",
            "detail": "上海 HR 平均 8 秒扫一份简历，数字是最快的信任凭证，你已经领先多数应届生。",
            "evidence": f"{sig['quantified_bullets']}/{sig['bullet_count']} 条经历含量化表达",
        })
    if sig["shanghai_exp"]:
        strengths.append({
            "title": "有上海本地经历",
            "detail": "上海企业普遍担心外地生源的稳定性，本地实习/项目是最直接的留沪证据。",
            "evidence": "简历中出现上海 / 张江 / 临港等本地信号",
        })
    if profile["degree"] in ("本科", "硕士") and any(t in profile["school"] for t in K.SCHOOL_TIERS["top"]):
        strengths.append({
            "title": "院校背景匹配本科主力岗",
            "detail": "上海校招本科岗占 69.7%，双一流背景在简历初筛阶段有明确加成。",
            "evidence": profile["school"],
        })
    if len(sig["strong_verbs"]) >= 4:
        strengths.append({
            "title": "结果型动词使用到位",
            "detail": "“主导 / 搭建 / 优化 / 落地”这类词能快速传递主导权，比“参与”高一个量级。",
            "evidence": "、".join(sig["strong_verbs"][:6]),
        })
    if len(sig["skills"]) >= 8:
        strengths.append({
            "title": f"技能栈覆盖 {len(sig['skills'])} 项",
            "detail": "技能密度足够支撑多个岗位方向，便于做 A/B 版本投递。",
            "evidence": "、".join(sig["skills"][:8]),
        })
    if len(sections.get("internship", [])) >= 2:
        strengths.append({
            "title": "有一段可展开的实习经历",
            "detail": "上海本科岗竞争最激烈的恰恰是“无实习”人群，有实习就已经进入初筛的优先队列。",
            "evidence": "实习模块共 " + str(len(sections["internship"])) + " 行原始描述，可继续深挖成 3 条成果",
        })
    if sections.get("project") and profile["role"]:
        strengths.append({
            "title": "项目经历与目标岗位可形成证据链",
            "detail": "校招面试官更愿意聊项目细节，项目是把“会什么”变成“做过什么”的最低成本载体。",
            "evidence": "已识别项目模块，建议按 STAR 重构为 2–3 条",
        })
    if len(sig["skills"]) >= 4:
        strengths.append({
            "title": "已具备岗位常用工具栈",
            "detail": "工具不在多而在能讲清使用场景，把“会用”升级为“用它解决过什么问题”。",
            "evidence": "、".join(sig["skills"][:5]),
        })

    # ---- 硬伤
    if sig["quant_ratio"] < 0.35:
        flaws.append({
            "title": "全篇几乎看不到结果，数字密度不达标",
            "detail": f"{sig['bullet_count']} 条经历里只有 {sig['quantified_bullets']} 条带量化（{int(sig['quant_ratio']*100)}%）。"
                      "上海 HR 的判断逻辑是“没写结果 = 没产生结果”，这类简历在初筛阶段直接被归为“学生气”。",
            "fix": "每条经历至少补 1 个数字：规模（人数/数据量）、效率（时长/耗时）、结果（%/金额/排名）。",
            "severity": 9,
        })
    if coverage["must_all"] and coverage["must"] < 0.6:
        missing = [m for m in coverage["must_all"] if m not in must_hit]
        flaws.append({
            "title": f"JD 核心要求缺失 {len(missing)} 项",
            "detail": "岗位硬性技能没有在简历中形成证据链，ATS 与 HR 关键词检索都会漏掉你。",
            "fix": "优先补：" + "、".join(missing[:5]) + "；没有直接经验就写迁移证据（课程/自学项目/相邻技能）。",
            "severity": 9,
        })
    if len(sig["weak_phrases"]) >= 3:
        flaws.append({
            "title": "表达停留在“参与/协助/了解”层级",
            "detail": f"检测到 {len(sig['weak_phrases'])} 个弱表达：" + "、".join(sig["weak_phrases"][:6]) +
                      "。这类词把主导权交了出去，读者无法判断你的真实贡献。",
            "fix": "每个弱动词后面追问一句“我具体交付了什么”，改写成“动作 + 对象 + 方法 + 结果”。",
            "severity": 8,
        })
    if sig["star_avg"] < 2.6:
        flaws.append({
            "title": "经历缺少 STAR 闭环",
            "detail": f"平均 STAR 完整度 {sig['star_avg']}/4，多数条目只有“做了什么”，没有“为什么做、怎么做、结果如何”。",
            "fix": "按“背景 1 句 + 任务 1 句 + 行动 2 句 + 结果 1 句”重排，控制在 3 行以内。",
            "severity": 8,
        })
    if not sig["shanghai_exp"]:
        flaws.append({
            "title": "没有上海本地锚点",
            "detail": "上海岗位占全国 12.47%，本地候选人池极大。无本地经历时，HR 会默认你“投着试试”，稳定性存疑。",
            "fix": "补充上海相关证据：本地实习/竞赛/志愿活动，或在求职意向里写明来沪时间与长期规划。",
            "severity": 7,
        })
    missing_sections = [SECTION_LABEL[k] for k in ("education", "skill", "internship", "project")
                        if not sections.get(k)]
    if missing_sections:
        flaws.append({
            "title": "简历结构缺块：" + "、".join(missing_sections),
            "detail": "校招简历的标准结构是：基本信息 → 教育 → 实习/项目 → 技能证书 → 荣誉。缺块会让筛选者认为信息不完整。",
            "fix": "按标准顺序补齐，模块标题用加粗小标题，一页以内。",
            "severity": 6,
        })
    if sig["char_len"] < 500:
        extra.append(f"篇幅仅 {sig['char_len']} 字，信息量不足以支撑一次 15 分钟的电话初筛。")
    elif sig["char_len"] > 3200:
        extra.append(f"篇幅 {sig['char_len']} 字，超过一页 A4 容量，建议压缩到 1200–1800 字。")
    if not (sig["complete_checks"][0]):
        extra.append("未检测到手机号/邮箱，HR 无法在 10 秒内联系你，这是低级但高频的失误。")
    if sig.get("suspicious_email") and not sig.get("phone"):
        extra.append("邮箱像公共免费邮箱，建议换学校邮箱或实名邮箱，HR 会更信任。")
    if sig.get("time_issues"):
        extra.append("发现时间倒挂：" + "、".join(sig["time_issues"][:3]) + "，起止时间写反会直接被质疑真实性。")
    if sig.get("school_local") and not sig.get("shanghai_exp"):
        extra.append(f"检测到「{sig['school_local']}」本地高职/专科背景，建议在求职意向里明确留沪意愿与可到岗时间。")
    # ---- 兜底短板：保证任何简历都能给出 3 条可执行问题
    if not sig["complete_checks"][5]:
        flaws.append({
            "title": "没有写求职意向，投递意图不明确",
            "detail": "同一份简历投多个岗位时，HR 无法判断你到底想要什么，容易被归入“海投”。",
            "fix": "在基本信息下方加一行：求职意向｜目标岗位｜可到岗时间｜期望城市（上海）。",
            "severity": 5,
        })
    if not sig["complete_checks"][4]:
        flaws.append({
            "title": "荣誉/证书模块缺失",
            "detail": "上海本科岗简历高度同质化，奖学金、竞赛、证书是最低成本的差异化信号。",
            "fix": "补 2–3 条含金量的奖项或证书，标注排名/比例（如专业前 5%）。",
            "severity": 5,
        })
    if sig["bullet_count"] < 5:
        flaws.append({
            "title": "可写的经历条数偏少",
            "detail": f"目前仅 {sig['bullet_count']} 条经历描述，难以支撑 15 分钟面试的追问深度。",
            "fix": "把课程设计、竞赛、社团项目各拆出 2 条，按 STAR 写清职责与结果。",
            "severity": 4,
        })
    if sig["quant_ratio"] >= 0.35 and not re.search(r"(周期|每月|每周|日均|季度|半年|全年|统计口径)", text):
        flaws.append({
            "title": "有数字，但缺少统计口径",
            "detail": "上海 HR 与业务面试官会追问“这个百分比怎么算的”，口径不清会被判定为包装。",
            "fix": "每个数字后补一句口径：统计周期 + 基线值 + 数据来源。",
            "severity": 4,
        })
    if len(sig["skills"]) >= 5 and not re.search(r"(熟练|精通|掌握|使用|基于)", text):
        flaws.append({
            "title": "技能区只有名词，没有掌握程度",
            "detail": "罗列工具名无法证明能力，面试官无法判断你是“听过”还是“做过”。",
            "fix": "每项技能后加一个使用场景或产出，如“SQL：独立完成 10 万行级取数与看板搭建”。",
            "severity": 4,
        })
    if not re.search(r"(\d+\s*人|团队|小组|协作|跨部门)", text):
        flaws.append({
            "title": "没有交代团队规模与你的协作角色",
            "detail": "HR 无法判断你是核心执行者还是边缘参与者，这是应届简历最常见的“贡献模糊”。",
            "fix": "每条经历补一句：团队 X 人，我负责 Y 模块，与 Z 角色协作。",
            "severity": 4,
        })
    generic = [
        {
            "title": "与同岗候选人的差异化证据不足",
            "detail": "简历目前只回答了“做过什么”，没有回答“凭什么比同岗位的其他人更好”。",
            "fix": "从排名、奖项、规模、难度里选一个维度补硬证据（如前 5%、10 万级数据、0→1 搭建）。",
            "severity": 3,
        },
        {
            "title": "缺少“难度”信号，经历显得可替代",
            "detail": "上海同岗位简历高度同质，没有难点的经历会被默认成“谁都能做”。",
            "fix": "每条经历点出一个具体难点（数据量、并发、跨部门、 deadline）及你的解法。",
            "severity": 3,
        },
    ]
    for g in generic:
        if len(flaws) >= 3:
            break
        flaws.append(dict(g))

    order = ["岗位关键词", "量化", "上海", "院校", "结果型", "技能栈", "实习", "项目", "工具栈"]
    strengths.sort(key=lambda x: next((i for i, k in enumerate(order) if k in x["title"]), 99))
    strengths = strengths[:4] or [{
        "title": "暂未识别到明显优势",
        "detail": "当前版本信息密度偏低，先按下方重塑建议补齐量化与结构。",
        "evidence": "—",
    }]
    flaws = sorted(flaws, key=lambda x: -x["severity"])
    fatal = flaws[:3]

    return {
        "strengths": strengths,
        "fatal": fatal,
        "other_issues": extra + [f["title"] for f in flaws[3:]],
        "all_flaws": flaws,
    }


# ------------------------------------------------------------------ 经历重塑
def _clean_object(text: str) -> str:
    s = _clean_line(text)
    s = re.sub(r"^(19|20)\d{2}\s*[./年\-]\s*\d{1,2}.*?[\s　]+", "", s)
    s = re.sub(r"^(参与|协助|配合|负责|帮助|跟进了?|完成了?|参加了?|学习了?)\s*", "", s)
    s = re.sub(r"(等工作|等相关工作|等事项|等相关事项|等)$", "", s)
    s = re.sub(r"[，,。；;]+$", "", s)
    return s[:46]


def _metric_category(role: str) -> str:
    r = (role or "").lower()
    if any(k in r for k in ("数据", "算法", "bi", "商业分析", "统计")):
        return "数据"
    if any(k in r for k in ("产品", "pm")):
        return "产品"
    if any(k in r for k in ("运营", "市场", "品牌", "营销", "电商", "新媒体")):
        return "运营"
    if any(k in r for k in ("硬件", "芯片", "fpga", "工艺", "制造")):
        return "硬件"
    if any(k in r for k in ("开发", "测试", "qa", "后端", "前端", "服务端")):
        return "技术"
    return "职能"


POLISH = {"写了": "输出", "做了": "完成", "弄了": "搭建", "搞了": "推进", "用了": "使用"}
TAIL_FIX = {"了解了": "梳理了", "协助": "承担", "配合": "协同"}


def _polish_clause(clause: str) -> str:
    c = clause
    for k, v in POLISH.items():
        c = c.replace(k, v)
    for w, (up, _) in K.REWRITE_VERBS.items():
        if c.startswith(w):
            c = up + c[len(w):]
            break
    for k, v in TAIL_FIX.items():
        c = c.replace(k, v)
    return c.strip("，,。；; ")


def _split_clauses(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[，,；;]", _clean_line(text)) if p.strip()]


def build_rewrites(bullets, sig, profile, limit=3) -> list[dict]:
    picked = [b for b in bullets if b["section"] in ("internship", "project")]
    picked = sorted(picked, key=lambda b: -(len(b["text"]) + (6 if b.get("context") else 0)))[:limit]
    cat = _metric_category(profile["role"])
    metrics = K.METRIC_BY_CATEGORY.get(cat, K.METRIC_BY_CATEGORY["职能"])
    out = []
    for i, b in enumerate(picked):
        text = b["text"]
        clauses = _split_clauses(text)
        core = _polish_clause(clauses[0])[:52] if clauses else text[:52]
        tail = "，".join(_polish_clause(c) for c in clauses[1:3])
        body = core + ("，" + tail if tail else "")
        body = body[:74]
        tools = [n for n, _ in detect_keywords(text)][:3]
        body_low = body.lower()
        method = ""
        if tools and not any(t.lower() in body_low for t in tools):
            method = "基于" + "、".join(tools)
        weak = [w for w in K.WEAK_PHRASES if w in text][:3]
        has_num = bool(re.search(K.QUANT_PATTERN, text))
        upgrade, note = "", "确认这条经历里你独立负责的部分"
        for w, (up, tip) in K.REWRITE_VERBS.items():
            if text.strip().startswith(w):
                upgrade, note = up, tip
                break
        metric = metrics[i % len(metrics)]
        result = ("补充变化幅度（如 X% → Y%），并写清统计周期" if has_num
                  else f"{metric}，请填真实数值")
        after = body + (("，" + method) if method else "") + f"，【量化：{result}】"
        star = {
            "S": b.get("context") or "【补充：业务/项目背景，1 句说清规模】",
            "T": f"{core}，目标是【补充：可衡量的目标】",
            "A": (("使用" + "、".join(tools)) if tools else "【补充：方法/工具】")
                 + "，拆解为【步骤 1 / 步骤 2】，解决【关键难点】",
            "R": f"【量化：{result}】",
        }
        issues = []
        if not has_num:
            issues.append("无任何量化结果")
        if weak:
            issues.append("弱表达：" + "、".join(weak))
        if not b.get("context"):
            issues.append("缺少公司/项目背景，读者不知道你在什么量级里做事")
        if len(text) > 70:
            issues.append("单条过长，HR 扫读时抓不到重点")
        out.append({
            "before": text,
            "after": after,
            "star": star,
            "issues": issues or ["结构基本完整，可再压缩 10–15 字"],
            "todo": [
                note,
                f"补 1 个结果指标：{metric}",
                "确认数字口径（统计周期、基线值），面试会被追问",
            ],
            "is_estimate": not has_num,
        })
    return out


def quantify_checklist(profile) -> list[str]:
    cat = _metric_category(profile["role"])
    base = K.METRIC_BY_CATEGORY.get(cat, K.METRIC_BY_CATEGORY["职能"])
    common = ["这段经历覆盖多少人 / 多少数据量 / 多少订单？", "你让某个指标从多少变成多少？",
              "你的动作节省了多少时间或成本？", "团队几个人，你负责其中哪一块？", "周期多长，交付频率如何？"]
    return (base[:3] + common)[:6]


# ------------------------------------------------------------------ 面试预测
def predict_questions(profile, sig, coverage, industry) -> list[dict]:
    sig_flags = {
        "no_quant": sig["quant_ratio"] < 0.35,
        "nonlocal": "上海" not in profile["school"] and not sig["shanghai_exp"],
        "gap": bool(coverage["must_all"]) and coverage["must"] < 0.6,
    }
    gap_name = next((m for m in coverage["must_all"] if m not in coverage["must_hit"]), "核心技能")
    stack = "、".join(sig["skills"][:3]) or "你项目里的技术栈"
    scored = []
    for q in K.QUESTION_BANK:
        s = 0.0
        if industry in q.get("tags", []):
            s += 3
        if profile["role"] in q.get("tags", []):
            s += 3
        if q.get("tags") == ["通用"] or "通用" in q.get("tags", []):
            s += 1.5
        if q.get("when") and sig_flags.get(q["when"]):
            s += 5
        if q["id"] == "proj_deep":
            s += 2.5
        scored.append((s, q))
    scored.sort(key=lambda x: -x[0])
    chosen, seen = [], set()
    for _, q in scored:
        if q["id"] in seen:
            continue
        seen.add(q["id"])
        text = q["q"].replace("{industry}", industry).replace("{gap}", gap_name).replace("{stack}", stack)
        chosen.append({
            "question": text,
            "point": q["point"],
            "frame": q["frame"],
            "trap": q["trap"],
        })
        if len(chosen) == 3:
            break
    return chosen


# ------------------------------------------------------------------ 总装
def analyze(payload: dict[str, Any]) -> dict[str, Any]:
    resume = _norm(payload.get("resume", ""))
    jd = _norm(payload.get("jd", ""))
    role = (payload.get("target_role") or "").strip() or "数据分析"
    industry = (payload.get("target_industry") or "").strip() or "互联网/软件开发"

    degree = payload.get("degree") or ""
    if not degree:
        for d in ("博士", "硕士", "本科", "专科", "大专"):
            if d in resume:
                degree = "专科" if d == "大专" else d
                break
    degree = degree or "本科"

    school = (payload.get("school") or "").strip()
    if not school:
        m = re.search(r"([\u4e00-\u9fa5]{2,12}(?:大学|学院|职业技术学校|高级技工学校))", resume)
        school = m.group(1) if m else "未填写"
    major = (payload.get("major") or "").strip() or "未填写"
    profile = {"school": school, "major": major, "degree": degree, "role": role, "industry": industry}

    sections = parse_sections(resume)
    bullets = extract_bullets(sections)
    sig = analyze_signals(resume, bullets, sections)

    req = jd_requirements(jd, role, industry)
    resume_low = resume.lower()
    must_hit = [k for k in req["must"] if _hit(k, resume_low)]
    nice_hit = [k for k in req["nice"] if _hit(k, resume_low)]
    coverage = {
        "must": round(len(must_hit) / len(req["must"]), 3) if req["must"] else 0.0,
        "nice": round(len(nice_hit) / len(req["nice"]), 3) if req["nice"] else 0.0,
        "must_hit": must_hit, "must_all": req["must"],
        "nice_hit": nice_hit, "nice_all": req["nice"],
    }
    if not req["must"] and not req["nice"]:
        coverage["must"] = 0.5

    overall, dims = score_resume(sig, req, coverage)
    pct = percentile_of(overall)
    diag = build_diagnosis(sig, req, coverage, dims, profile, sections)

    industry_info = K.INDUSTRIES.get(industry, K.INDUSTRIES["互联网/软件开发"])
    matched_roles = [k for k, als in K.ROLE_ALIASES.items() if any(a in role.lower() for a in als + [k])]
    position = matched_roles[0] if matched_roles else "通用岗"

    report = {
        "profile": profile,
        "market": {
            "city": K.MARKET_BASE["city"],
            "job_share": K.MARKET_BASE["job_share"],
            "avg_salary": K.MARKET_BASE["avg_salary"],
            "bachelor_ratio": K.MARKET_BASE["bachelor_ratio"],
            "industry": industry,
            "industry_salary": industry_info["salary"],
            "industry_competition": industry_info["competition"],
            "industry_growth": industry_info["growth"],
            "industry_prefer": industry_info["prefer"],
        },
        "score": overall,
        "percentile": pct,
        "dimensions": dims,
        "signals": {
            "char_len": sig["char_len"],
            "bullet_count": sig["bullet_count"],
            "quant_ratio": int(sig["quant_ratio"] * 100),
            "quantified_bullets": sig["quantified_bullets"],
            "star_avg": sig["star_avg"],
            "weak_count": len(sig["weak_phrases"]),
            "strong_count": len(sig["strong_verbs"]),
            "skills": sig["skills"],
            "shanghai_exp": sig["shanghai_exp"],
            "phone": sig.get("phone", False),
            "email": sig.get("email", False),
            "time_issues": sig.get("time_issues", []),
            "school_top": sig.get("school_top", ""),
            "school_local": sig.get("school_local", ""),
        },
        "coverage": {
            "must_hit": must_hit, "must_all": req["must"],
            "nice_hit": nice_hit, "nice_all": req["nice"],
            "must_rate": int(coverage["must"] * 100), "nice_rate": int(coverage["nice"] * 100),
        },
        "diagnosis": diag,
        "rewrites": build_rewrites(bullets, sig, profile),
        "checklist": quantify_checklist(profile),
        "questions": predict_questions(profile, sig, coverage, industry),
        "actions": build_actions(sig, coverage, profile),
    }
    report["markdown"] = to_markdown(report)
    return report


def build_actions(sig, coverage, profile) -> list[dict]:
    acts = []
    if sig["quant_ratio"] < 0.35:
        acts.append({"step": "今天", "action": "给每条经历补 1 个数字（规模/效率/结果三选一）",
                     "why": "量化是从“学生作业”跨到“业务成果”的唯一硬证据"})
    if coverage["must_all"] and coverage["must"] < 0.6:
        miss = [m for m in coverage["must_all"] if m not in coverage["must_hit"]][:3]
        acts.append({"step": "本周", "action": "补 " + "、".join(miss) + " 的可验证证据（练手项目/证书/课程作业）",
                     "why": "上海 HR 用 JD 关键词做机器初筛，缺口直接等于不通过"})
    if not sig["shanghai_exp"]:
        acts.append({"step": "本周", "action": "把求职意向改为“可即时到岗、计划长期留沪”，并补一个上海本地项目或志愿经历",
                     "why": "上海岗位占全国 12.47%，本地锚点决定 HR 对你稳定性的判断"})
    acts.append({"step": "投递前", "action": f"按 {profile['role']} 做 A/B 两版简历，标题与首屏关键词分别对齐两类 JD",
                 "why": "上海同岗竞争极高，通用简历的初筛命中率明显低于定制版"})
    acts.append({"step": "面试前", "action": "把 3 个预测题各写 150 字逐字稿，录音回听一遍",
                 "why": "STAR 讲不清是应届生终面淘汰的第一原因"})
    return acts[:5]


# ------------------------------------------------------------------ Markdown
def to_markdown(r: dict) -> str:
    p, m = r["profile"], r["market"]
    lines = [
        f"# {p['school']} · {p['major']} · {p['role']} 简历诊断报告",
        "",
        f"> 目标行业：**{p['industry']}**　学历：**{p['degree']}**　生成时间：{datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"## 一、匹配度总评：**{r['score']} / 100**（上海应届生{r['percentile']['label']}）",
        "",
        f"{r['percentile']['desc']}",
        "",
        "| 维度 | 得分 | 权重 |",
        "| --- | --- | --- |",
    ]
    for d in r["dimensions"]:
        lines.append(f"| {d['name']} | {d['score']} | {d['weight']}% |")
    lines += ["", f"**上海市场基准**：应届岗位占全国 **{m['job_share']}%**，平均招聘月薪 **{m['avg_salary']} 元**，"
                  f"本科岗占比 **{m['bachelor_ratio']}%**；{p['industry']} 薪资区间 **{m['industry_salary']}**，竞争度 **{m['industry_competition']}**。", ""]

    lines += ["## 二、简历诊断", "", "### 优势", ""]
    for s in r["diagnosis"]["strengths"]:
        lines.append(f"- **{s['title']}**：{s['detail']}（{s['evidence']}）")
    lines += ["", "### 硬伤", ""]
    for f in r["diagnosis"]["fatal"]:
        lines.append(f"- **{f['title']}**：{f['detail']}  \n  → 修法：{f['fix']}")
    if r["diagnosis"]["other_issues"]:
        lines += ["", "### 其他问题", ""] + [f"- {x}" for x in r["diagnosis"]["other_issues"]]

    lines += ["", "## 三、经历重塑（STAR）", ""]
    for i, w in enumerate(r["rewrites"], 1):
        lines += [f"### {i}. 原文", f"> {w['before']}", "",
                  f"**问题**：{'；'.join(w['issues'])}", "",
                  f"**重写**：{w['after']}", "",
                  f"- S：{w['star']['S']}", f"- T：{w['star']['T']}",
                  f"- A：{w['star']['A']}", f"- R：{w['star']['R']}", ""]
        lines += ["**待补数据**：" + "；".join(w["todo"]), ""]
    lines += ["### 量化补全清单", ""] + [f"{i}. {c}" for i, c in enumerate(r["checklist"], 1)]

    lines += ["", "## 四、岗位匹配：3 个加分项 / 3 个致命短板", "", "**加分项**", ""]
    for i, s in enumerate(r["diagnosis"]["strengths"][:3], 1):
        lines.append(f"{i}. **{s['title']}** — {s['detail']}")
    lines += ["", "**致命短板**", ""]
    for i, f in enumerate(r["diagnosis"]["fatal"], 1):
        lines.append(f"{i}. **{f['title']}** — {f['detail']}")
    lines += ["", f"关键词覆盖：硬性要求 **{r['coverage']['must_rate']}%**，加分项 **{r['coverage']['nice_rate']}%**。", ""]

    lines += ["## 五、面试预测（3 题）", ""]
    for i, q in enumerate(r["questions"], 1):
        lines += [f"**Q{i}. {q['question']}**", "",
                  f"- 考察点：{q['point']}", f"- 回答框架：{q['frame']}", f"- 避坑：{q['trap']}", ""]

    lines += ["## 六、行动清单", ""]
    for a in r["actions"]:
        lines.append(f"- **{a['step']}**：{a['action']}（{a['why']}）")
    lines += ["", "---", "本报告由本地规则引擎生成，量化占位符必须由本人核实后填写，拒绝虚构经历。"]
    return "\n".join(lines)
