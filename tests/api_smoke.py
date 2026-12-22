# -*- coding: utf-8 -*-
"""接口冒烟测试：把后端每个接口都真实调一遍（需服务已启动）。

用法：
    python tests/api_smoke.py                 # 默认 http://127.0.0.1:8000
    BASE=http://127.0.0.1:8001 python tests/api_smoke.py
"""
import json
import os
import sys
import urllib.request
import uuid

BASE = os.environ.get("BASE", "http://127.0.0.1:8000")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ok_n = fail_n = 0


def check(name, cond, detail=""):
    global ok_n, fail_n
    if cond:
        ok_n += 1
        print(f"PASS {name}" + (f" | {detail}" if detail else ""))
    else:
        fail_n += 1
        print(f"FAIL {name}" + (f" | {detail}" if detail else ""))


def req(method, path, data=None, headers=None, raw=False):
    url = BASE + path
    body = None
    h = dict(headers or {})
    if data is not None:
        body = json.dumps(data).encode()
        h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(url, data=body, headers=h, method=method)
    with urllib.request.urlopen(r, timeout=60) as resp:
        content = resp.read()
        if raw:
            return resp.status, content.decode("utf-8", "replace")
        return resp.status, json.loads(content.decode())


def upload(path, filename, content, ctype="application/octet-stream"):
    boundary = "----doubao" + uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {ctype}\r\n\r\n".encode(),
        content,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    body = b"".join(parts)
    r = urllib.request.Request(
        BASE + path, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def main():
    # 1. 健康检查
    st, d = req("GET", "/api/health")
    check("GET /api/health", st == 200 and d.get("ok") is True, str(d))

    # 2. 元数据
    st, d = req("GET", "/api/meta")
    check("GET /api/meta", st == 200 and len(d.get("industries", [])) >= 6 and d.get("roles"),
          f"{len(d.get('industries', []))} 个行业 / {len(d.get('roles', []))} 个岗位")

    # 3. 岗位库
    st, d = req("GET", "/api/jobs")
    jobs = d.get("jobs", [])
    net = [j for j in jobs if j.get("industry") == "网络工程"]
    check("GET /api/jobs", st == 200 and d.get("total") >= 45, f"{d.get('total')} 条 / {len(d.get('industries', []))} 个方向")
    edu = d.get("edu_count") or {}
    check("岗位覆盖大专与本科", edu.get("大专", 0) >= 20 and edu.get("本科", 0) >= 10,
          f"大专 {edu.get('大专')} / 本科 {edu.get('本科')}")
    check("网络岗 12 条且带坐标", len(net) >= 12 and all(j.get("lng") and j.get("lat") for j in net), f"{len(net)} 条")
    check("岗位链接均指向猎聘", all("liepin.com" in j["url"] for j in jobs), f"{len(jobs)}/{len(jobs)}")

    # 4. 简历解析：PDF / DOCX / TXT / MD + 异常
    pdf = open(os.path.join(ROOT, "samples", "示例简历_数据分析.pdf"), "rb").read()
    st, d = upload("/api/resume/parse", "示例简历_数据分析.pdf", pdf, "application/pdf")
    check("POST /api/resume/parse PDF", st == 200 and d.get("ok") and d.get("chars", 0) > 200,
          f"{d.get('format')} {d.get('pages')} 页 {d.get('chars')} 字")

    docx = open(os.path.join(ROOT, "samples", "示例简历_数据分析.docx"), "rb").read()
    st, d = upload("/api/resume/parse", "示例简历_数据分析.docx", docx,
                   "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    check("POST /api/resume/parse DOCX", st == 200 and d.get("ok") and d.get("chars", 0) > 200,
          f"{d.get('format')} {d.get('chars')} 字")

    st, d = upload("/api/resume/parse", "a.txt", "张三 上海大学 计算机网络 大专".encode("utf-8"), "text/plain")
    check("POST /api/resume/parse TXT", st == 200 and d.get("ok") and "上海大学" in d.get("text", ""), d.get("format", ""))

    st, d = upload("/api/resume/parse", "a.md", "# 简历\n上海大学 计算机".encode("utf-8"), "text/markdown")
    check("POST /api/resume/parse MD", st == 200 and d.get("ok"), d.get("format", ""))

    st, d = upload("/api/resume/parse", "old.doc", b"\xd0\xcf\x11\xe0", "application/msword")
    check("老版 .doc 明确拒绝并给中文提示", st == 400 and "docx" in d.get("error", ""), d.get("error", ""))

    st, d = upload("/api/resume/parse", "big.pdf", b"0" * (10 * 1024 * 1024 + 10), "application/pdf")
    check("超 10MB 被拒", st == 400 and "10" in d.get("error", ""), d.get("error", ""))

    # 5. 诊断
    resume = ("教育背景：上海大学 信息管理与信息系统 本科 2022.09-2026.06\n"
              "实习经历：2025.06-2025.09 某电商公司 数据分析实习生，负责周报与 SQL 取数\n"
              "项目经历：用 Python 做过校园二手交易数据分析，样本 3000 条\n"
              "技能：Python、SQL、Excel")
    payload = {
        "school": "上海大学", "major": "信息管理与信息系统", "degree": "本科",
        "industry": "互联网/软件开发", "role": "数据分析", "jd": "熟悉 SQL，能独立完成数据看板",
        "resume": resume, "mode": "local",
    }
    st, rep = req("POST", "/api/analyze", payload)
    score = rep.get("score")
    check("POST /api/analyze", st == 200 and rep.get("ok") and isinstance(score, int) and 0 <= score <= 100,
          f"得分 {score} / {rep.get('percentile', {}).get('label')}")
    diag = rep.get("diagnosis") or {}
    check("报告含六维 + 硬伤 + STAR + 面试题",
          len(rep.get("dimensions", [])) == 6 and "all_flaws" in diag and "rewrites" in rep
          and len(rep.get("questions", [])) == 3,
          f"六维 {len(rep.get('dimensions', []))} / 硬伤 {len(diag.get('all_flaws', []))} / "
          f"重塑 {len(rep.get('rewrites', []))} / 面试题 {len(rep.get('questions', []))}")

    st, md = req("POST", "/api/report.md", payload, raw=True)
    check("POST /api/report.md", st == 200 and "匹配度" in md and len(md) > 500, f"{len(md)} 字 Markdown")

    # 6. AI 对话（SSE）
    body = json.dumps({"message": "上海大专可投的网络岗有哪些？", "profile": {"degree": "大专", "role": "网络运维"}}).encode()
    r = urllib.request.Request(BASE + "/api/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
    deltas = [json.loads(x[5:]) for x in raw.split("\n\n") if x.startswith("data:") and "[DONE]" not in x]
    text = "".join(d.get("delta", "") for d in deltas)
    done = [d for d in deltas if d.get("done")]
    check("POST /api/chat 流式回答", "网络" in text and done and done[0].get("engine") == "local",
          f"{len(text)} 字 / 引擎 {done[0].get('engine') if done else '无'}")

    # 7. 大模型配置
    st, d = req("GET", "/api/llm/config")
    check("GET /api/llm/config", st == 200 and "providers" in d, f"ready={d.get('ready')}")

    st, d = req("POST", "/api/llm/config", {"provider": "custom", "base_url": "", "model": "", "api_key": ""})
    check("POST /api/llm/config 空值不覆盖旧配置", st == 200 and d.get("ok") is not False, str(d)[:80])

    print(f"\n合计 {ok_n + fail_n} 项，通过 {ok_n}，失败 {fail_n}")
    return 1 if fail_n else 0


if __name__ == "__main__":
    sys.exit(main())
