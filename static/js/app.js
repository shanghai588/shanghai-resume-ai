/* 上海大学生 AI 简历智能分析求职助手 · 前端逻辑 */

const $ = (id) => document.getElementById(id);
const state = { report: null, meta: null };

const DEMO = {
  school: "上海大学",
  major: "信息管理与信息系统",
  degree: "本科",
  industry: "电商/运营",
  role: "数据分析",
  jd: `岗位职责：
1. 负责业务数据的提取、清洗与指标体系搭建，输出日报/周报；
2. 通过漏斗分析与 A/B 测试定位增长问题，推动策略落地；
3. 与产品、运营协作，搭建可视化看板。
任职要求：
1. 本科及以上，统计、数学、计算机相关专业；
2. 熟练使用 SQL、Python（Pandas），熟悉 Tableau 等可视化工具；
3. 有 A/B 测试经验，逻辑清晰，抗压能力强。`,
  resume: `教育背景
上海大学  信息管理与信息系统  本科  2022.09-2026.06
主修课程：数据库原理、统计学、Python 数据分析、管理信息系统

实习经历
2025.06-2025.09  某电商科技有限公司  数据分析实习生
· 参与用户增长项目，协助整理每日运营数据
· 负责制作周报，配合运营团队完成活动复盘
· 使用 SQL 提取数据，了解了一些埋点逻辑

项目经历
2024.09-2025.01  校园二手交易平台  课程项目
· 参与需求讨论，负责部分页面设计
· 使用 Excel 统计用户反馈，写了分析报告
· 项目获得课程优秀作业

校园经历
2023.09-2024.06  学院学生会  干事
· 参与组织迎新晚会，协助现场执行
· 负责公众号推文排版

技能证书
SQL、Python 基础、Excel、CET-4

自我评价
认真负责，学习能力强，有团队精神，能吃苦耐劳。`
};

/* ------------------------------------------------------------ 初始化 */
async function init() {
  try {
    const res = await fetch("/api/meta");
    state.meta = await res.json();
    const sel = $("industry");
    sel.innerHTML = state.meta.industries.map((i) => `<option>${i}</option>`).join("");
    $("roleList").innerHTML = state.meta.roles.map((r) => `<option value="${r}">`).join("");
  } catch (e) {
    console.warn("meta 加载失败", e);
  }
  await loadLLM();
}

async function loadLLM() {
  try {
    const cfg = await (await fetch("/api/llm/config")).json();
    state.llm = cfg;
    const dot = document.querySelector("#btnModel .status-dot");
    dot.classList.toggle("on", !!cfg.ready);
    dot.classList.toggle("err", !!cfg.has_key && !cfg.ready);
    const hint = $("llmHint");
    hint.innerHTML = cfg.ready
      ? (cfg.provider === "local"
          ? `已连接 本地模型 ${esc(cfg.model)} · 离线可用`
          : (cfg.keyless
              ? `已连接 免密钥模型 · 无需 Key${cfg.cooldown > 0 ? ` · 冷却 ${cfg.cooldown}s` : ""}`
              : `已连接 ${esc(cfg.model)}`))
      : '未配置 · <b class="hint-go">点这里设置</b>';
    if (cfg.provider === "free" && cfg.cooldown > 0 && !state.cdTimer) {
      state.cdTimer = setTimeout(() => {
        state.cdTimer = null;
        loadLLM();
      }, Math.min(cfg.cooldown * 1000 + 600, 46000));
    }
    const box = $("llmMode");
    box.disabled = false;
    box.checked = !!cfg.ready;
    box.closest(".switch").classList.toggle("switch-off", !cfg.ready);
    if (!box.dataset.bound) {
      box.dataset.bound = "1";
      box.addEventListener("click", (e) => {
        if (state.llm && state.llm.ready) return;
        e.preventDefault();
        openModal(true);
      });
    }
  } catch (e) {
    console.warn("模型配置读取失败", e);
  }
}

/* ------------------------------------------------------------ 表单 */
function fillDemo() {
  $("school").value = DEMO.school;
  $("major").value = DEMO.major;
  $("degree").value = DEMO.degree;
  $("industry").value = DEMO.industry;
  $("role").value = DEMO.role;
  $("jd").value = DEMO.jd;
  $("resume").value = DEMO.resume;
  $("resume").focus();
  $("resume").scrollTop = 0;
}

function collect() {
  return {
    school: $("school").value.trim(),
    major: $("major").value.trim(),
    degree: $("degree").value,
    target_industry: $("industry").value,
    target_role: $("role").value.trim(),
    jd: $("jd").value.trim(),
    resume: $("resume").value.trim(),
    mode: $("llmMode").checked && !$("llmMode").disabled ? "llm" : "local",
  };
}

const STEPS = ["正在解析简历结构…", "正在比对上海校招基准…", "正在计算匹配度与硬伤…", "正在重写经历与预测面试题…"];

async function submit(e) {
  e.preventDefault();
  const data = collect();
  if (!data.resume) { $("resume").focus(); flash($("resume")); return; }

  $("emptyState").classList.add("hidden");
  $("report").classList.add("hidden");
  $("loading").classList.remove("hidden");
  $("btnAnalyze").disabled = true;
  let idx = 0;
  $("loadingText").textContent = STEPS[0];
  const timer = setInterval(() => {
    idx = (idx + 1) % STEPS.length;
    $("loadingText").textContent = STEPS[idx];
  }, 900);

  const useAI = data.mode === "llm" && (state.llm && state.llm.ready);
  const ruleData = { ...data, mode: "local" };
  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(ruleData),
    });
    const report = await res.json();
    if (!res.ok || report.ok === false) throw new Error(report.error || "分析失败");
    state.report = report;
    render(report);
    // 报告生成后自动切到「诊断报告」界面，导航高亮同步
    gotoView("report", { push: true });
    if (useAI) {
      state.aiPayload = data;
      ensureAISection();
      streamAI(data);
    }
  } catch (err) {
    $("loading").classList.add("hidden");
    $("emptyState").classList.remove("hidden");
    alert("分析失败：" + err.message + "\n请确认本地服务已启动（python app.py）。");
  } finally {
    clearInterval(timer);
    $("btnAnalyze").disabled = false;
  }
}

function flash(el) {
  el.style.borderColor = "var(--orange)";
  el.style.boxShadow = "0 0 0 3px rgba(255,106,0,.16)";
  setTimeout(() => { el.style.borderColor = ""; el.style.boxShadow = ""; }, 1400);
}

/* ------------------------------------------------------------ 渲染 */
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function render(r) {
  $("loading").classList.add("hidden");
  const el = $("report");
  el.classList.remove("hidden");
  el.innerHTML = `
    ${reportHead(r)}
    ${scoreCard(r)}
    ${dimsBlock(r)}
    ${diagnosisBlock(r)}
    ${rewriteBlock(r)}
    ${questionBlock(r)}
    ${actionBlock(r)}
    ${marketBlock(r)}
    ${r.llm_review ? llmBlock(r.llm_review) : ""}
  `;
  requestAnimationFrame(() => {
    el.querySelectorAll(".dim-fill").forEach((d) => { d.style.width = d.dataset.w + "%"; });
    const ring = el.querySelector(".ring-fg");
    if (ring) ring.style.strokeDashoffset = ring.dataset.offset;
  });
  bindAccordion();
}

function reportHead(r) {
  const p = r.profile;
  return `<div class="r-head">
    <div>
      <h2>${esc(p.school)} · ${esc(p.major)} · ${esc(p.role)}</h2>
      <p>目标行业 ${esc(p.industry)}　|　${esc(p.degree)}　|　引擎：${r.llm_used ? "规则引擎 + 大模型" : "本地规则引擎"}</p>
    </div>
    <div class="r-head-actions">
      <button class="ghost-btn" id="btnCopyMd" type="button" title="把 Markdown 报告复制到剪贴板">复制 Markdown</button>
      <button class="ghost-btn" id="btnPrint" type="button" title="打印或另存为 PDF">打印 / 存 PDF</button>
      <button class="ghost-btn" id="btnDownload" type="button">下载 Markdown 报告</button>
    </div>
  </div>`;
}

function scoreCard(r) {
  const C = 2 * Math.PI * 72;
  const offset = C * (1 - r.score / 100);
  return `<div class="score-card">
    <div class="ring-wrap">
      <svg viewBox="0 0 170 170" width="170" height="170">
        <defs><linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#ff8a2b"/><stop offset="100%" stop-color="#ff5c00"/>
        </linearGradient></defs>
        <circle class="ring-bg" cx="85" cy="85" r="72"/>
        <circle class="ring-fg" cx="85" cy="85" r="72" stroke-dasharray="${C.toFixed(1)}"
          stroke-dashoffset="${C.toFixed(1)}" data-offset="${offset.toFixed(1)}"/>
      </svg>
      <div class="ring-center">
        <span class="ring-score">${r.score}<em>/100</em></span>
        <span class="ring-max">匹配度评分</span>
        <span class="ring-tag">上海应届生 ${esc(r.percentile.label)}</span>
      </div>
    </div>
    <div class="score-meta">
      <h3>当前版本：<b>${scoreWord(r.score)}</b></h3>
      <p class="score-desc">${esc(r.percentile.desc)}</p>
      <div class="stat-grid">
        <div class="stat"><b>${r.signals.char_len}</b><span>正文字数</span></div>
        <div class="stat"><b>${r.signals.bullet_count}</b><span>经历条目</span></div>
        <div class="stat"><b>${r.signals.quant_ratio}%</b><span>量化覆盖率</span></div>
        <div class="stat"><b>${r.signals.star_avg}/4</b><span>STAR 均分</span></div>
      </div>
    </div>
  </div>`;
}

function scoreWord(s) {
  if (s >= 85) return "可直接冲头部";
  if (s >= 75) return "有竞争力，需打磨";
  if (s >= 65) return "过筛边缘，必须重写";
  if (s >= 55) return "大概率止步初筛";
  return "建议推倒重来";
}

function dimsBlock(r) {
  const dims = r.dimensions;
  return `<div class="section">
    <div class="section-title"><h3>六维竞争力</h3><span>按上海校招 HR 实际权重加权，总分 ${r.score}</span></div>
    <div class="dims">
      <div class="dim-list">
        ${dims.map((d) => `<div class="dim-row">
          <label>${esc(d.name)}</label>
          <div class="dim-track"><div class="dim-fill ${d.score < 55 ? "low" : ""}" data-w="${d.score}"></div></div>
          <div class="dim-val">${d.score}</div>
        </div>`).join("")}
      </div>
      <div class="radar-box">${radar(dims)}</div>
    </div>
  </div>`;
}

function radar(dims) {
  const cx = 115, cy = 100, R = 72;
  const pt = (i, radius) => {
    const a = (-90 + i * 60) * Math.PI / 180;
    return [cx + radius * Math.cos(a), cy + radius * Math.sin(a)];
  };
  const grid = [0.25, 0.5, 0.75, 1].map((k) =>
    `<polygon class="radar-grid" points="${dims.map((_, i) => pt(i, R * k).map((n) => n.toFixed(1)).join(",")).join(" ")}"/>`
  ).join("");
  const spokes = dims.map((_, i) => {
    const [x, y] = pt(i, R);
    return `<line class="radar-grid" x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`;
  }).join("");
  const poly = dims.map((d, i) => {
    const [x, y] = pt(i, Math.max(6, R * d.score / 100));
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  const labels = dims.map((d, i) => {
    const [x, y] = pt(i, R + 17);
    const anchor = Math.abs(x - cx) < 8 ? "middle" : x > cx ? "start" : "end";
    return `<text class="radar-label" x="${x.toFixed(1)}" y="${(y + 3).toFixed(1)}" text-anchor="${anchor}">${esc(d.name)}</text>`;
  }).join("");
  return `<svg viewBox="0 0 230 200">${grid}${spokes}<polygon class="radar-poly" points="${poly}"/>${labels}</svg>`;
}

function diagnosisBlock(r) {
  const good = r.diagnosis.strengths.slice(0, 3);
  const bad = r.diagnosis.fatal.slice(0, 3);
  return `<div class="section">
    <div class="section-title"><h3>简历诊断 · 3 个加分项 / 3 个致命短板</h3><span>每条结论都对应简历原文</span></div>
    <div class="cards-2">
      <div class="diag-card good">
        <div class="diag-head"><span class="dot green"></span><h4>核心加分项</h4></div>
        ${good.map((s, i) => `<div style="margin-bottom:10px">
          <div class="diag-head" style="margin-bottom:4px"><h4 style="font-size:12px">${i + 1}. ${esc(s.title)}</h4></div>
          <p>${esc(s.detail)}</p><span class="ev">${esc(s.evidence)}</span>
        </div>`).join("")}
      </div>
      <div class="diag-card bad">
        <div class="diag-head"><span class="dot red"></span><h4>致命短板</h4></div>
        ${bad.map((s, i) => `<div style="margin-bottom:10px">
          <div class="diag-head" style="margin-bottom:4px"><h4 style="font-size:12px">${i + 1}. ${esc(s.title)}</h4></div>
          <p>${esc(s.detail)}</p><span class="fix">修法：${esc(s.fix)}</span>
        </div>`).join("")}
      </div>
    </div>
    ${r.diagnosis.other_issues.length ? `<div class="rw-foot" style="border:1px solid var(--line);border-radius:11px;margin-top:12px">
      ${r.diagnosis.other_issues.slice(0, 5).map((t) => `<span class="chip warn">${esc(t)}</span>`).join("")}
    </div>` : ""}
  </div>`;
}

function rewriteBlock(r) {
  if (!r.rewrites.length) return "";
  return `<div class="section">
    <div class="section-title"><h3>经历重塑 · 从“做过什么”到“解决了什么”</h3><span>量化占位符须本人核实</span></div>
    ${r.rewrites.map((w, i) => `<div class="rewrite">
      <div class="rw-top">
        <div class="rw-col before"><span class="rw-tag">ORIGINAL · 第 ${i + 1} 段</span>
          <div class="rw-text">${esc(w.before)}</div>
          <ul class="issues">${w.issues.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        </div>
        <div class="rw-arrow">→</div>
        <div class="rw-col after"><span class="rw-tag">REWRITTEN · STAR</span>
          <div class="rw-text">${esc(w.after)}</div>
        </div>
      </div>
      <div class="rw-star">
        <div class="star-cell"><b>S 情境</b><span>${esc(w.star.S)}</span></div>
        <div class="star-cell"><b>T 任务</b><span>${esc(w.star.T)}</span></div>
        <div class="star-cell"><b>A 行动</b><span>${esc(w.star.A)}</span></div>
        <div class="star-cell"><b>R 结果</b><span>${esc(w.star.R)}</span></div>
      </div>
      <div class="rw-foot">${w.todo.map((t) => `<span class="chip ${w.is_estimate ? "warn" : ""}">${w.is_estimate ? "待补" : "核实"}｜${esc(t)}</span>`).join("")}</div>
    </div>`).join("")}
    <div class="rw-foot" style="border:1px solid var(--line);border-radius:11px;background:#fafbff">
      <strong style="font-size:11.5px;margin-right:4px">量化补全清单</strong>
      ${r.checklist.map((c) => `<span class="chip">${esc(c)}</span>`).join("")}
    </div>
  </div>`;
}

function questionBlock(r) {
  return `<div class="section">
    <div class="section-title"><h3>面试预测 · 3 道高频题</h3><span>基于 JD 缺口与上海企业偏好生成</span></div>
    <div class="questions">
      ${r.questions.map((q, i) => `<div class="q-card ${i === 0 ? "open" : ""}">
        <div class="q-head"><span class="q-no">Q${i + 1}</span><h4>${esc(q.question)}</h4><span class="q-chev">▾</span></div>
        <div class="q-body"><dl>
          <dt>考察点</dt><dd>${esc(q.point)}</dd>
          <dt>回答框架</dt><dd>${esc(q.frame)}</dd>
          <dt>避坑</dt><dd class="trap">${esc(q.trap)}</dd>
        </dl></div>
      </div>`).join("")}
    </div>
  </div>`;
}

function actionBlock(r) {
  return `<div class="section">
    <div class="section-title"><h3>行动清单</h3><span>按优先级排序，今天就能动手</span></div>
    <div class="timeline">
      ${r.actions.map((a) => `<div class="tl-item">
        <div class="tl-step">${esc(a.step)}</div><div class="tl-dot"></div>
        <div class="tl-body"><b>${esc(a.action)}</b><span>${esc(a.why)}</span></div>
      </div>`).join("")}
    </div>
  </div>`;
}

function marketBlock(r) {
  const m = r.market;
  return `<div class="section" id="marketAnchor">
    <div class="section-title"><h3>上海市场坐标</h3><span>猎聘 2026 届口径</span></div>
    <div class="market-bar">
      <div class="mk"><b>${m.job_share}<em>%</em></b><span>上海应届岗位占全国</span></div>
      <div class="mk"><b>${m.avg_salary.toLocaleString()}<em>元</em></b><span>应届生平均招聘月薪</span></div>
      <div class="mk"><b>${m.bachelor_ratio}<em>%</em></b><span>本科岗位占比</span></div>
      <div class="mk"><b>${esc(m.industry_salary)}</b><span>${esc(m.industry)} 薪资区间</span></div>
      <div class="mk-note">竞争度 ${esc(m.industry_competition)}　|　${esc(m.industry_growth)}　|　${esc(m.industry_prefer)}</div>
    </div>
  </div>`;
}

function llmBlock(md) {
  return `<div class="section">
    <div class="section-title"><h3>大模型深度点评</h3><span>与规则引擎结论交叉验证</span></div>
    <div class="llm-box"><h4>◈ 资深 HR 视角</h4><div class="md-body">${mdToHtml(md)}</div></div>
  </div>`;
}

/* 极简 Markdown 渲染（标题 / 粗体 / 列表 / 段落） */
function inlineMd(t) {
  return t
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<i>$2</i>");
}

function mdToHtml(md) {
  const lines = esc(md).split("\n");
  let html = "", list = null, quote = false, table = null;
  const closeList = () => { if (list) { html += `</${list}>`; list = null; } };
  const closeQuote = () => { if (quote) { html += "</blockquote>"; quote = false; } };
  const closeTable = () => { if (table) { html += "</tbody></table>"; table = null; } };
  const closeAll = () => { closeList(); closeQuote(); closeTable(); };

  const cells = (line) => line.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) { closeAll(); continue; }

    if (/^\|.*\|$/.test(line)) {
      const head = cells(line);
      const sep = (lines[i + 1] || "").trim();
      if (!table && /^\|[\s:|-]+\|$/.test(sep)) {
        closeList(); closeQuote();
        html += `<div class="md-table"><table><thead><tr>${head.map((c) => `<th>${inlineMd(c)}</th>`).join("")}</tr></thead><tbody>`;
        table = true; i++; continue;
      }
      if (table) { html += `<tr>${head.map((c) => `<td>${inlineMd(c)}</td>`).join("")}</tr>`; continue; }
    } else { closeTable(); }

    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) { closeAll(); html += `<h3>${inlineMd(h[2])}</h3>`; continue; }

    const q = line.match(/^(?:&gt;|>)\s?(.*)$/);
    if (q) {
      closeList();
      if (!quote) { html += "<blockquote>"; quote = true; }
      html += `<p>${inlineMd(q[1])}</p>`;
      continue;
    }
    closeQuote();

    const li = line.match(/^[-*•]\s+(.*)$/);
    if (li) { if (list !== "ul") { closeList(); html += "<ul>"; list = "ul"; } html += `<li>${inlineMd(li[1])}</li>`; continue; }
    const ol = line.match(/^\d+[.)]\s+(.*)$/);
    if (ol) { if (list !== "ol") { closeList(); html += "<ol>"; list = "ol"; } html += `<li>${inlineMd(ol[1])}</li>`; continue; }

    closeList();
    html += `<p>${inlineMd(line)}</p>`;
  }
  closeAll();
  return html;
}

function bindAccordion() {
  document.querySelectorAll(".q-head").forEach((h) => {
    h.addEventListener("click", () => h.parentElement.classList.toggle("open"));
  });
  const btn = $("btnDownload");
  if (btn) btn.addEventListener("click", downloadMd);
  const btnCopy = $("btnCopyMd");
  if (btnCopy) btnCopy.addEventListener("click", copyMarkdown);
  const btnPrint = $("btnPrint");
  if (btnPrint) btnPrint.addEventListener("click", () => window.print());
}

function downloadMd() {
  if (!state.report) return;
  const blob = new Blob([state.report.markdown], { type: "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `简历诊断报告_${state.report.profile.role || "校招"}.md`;
  a.click();
  URL.revokeObjectURL(a.href);
}

async function copyMarkdown() {
  if (!state.report) return;
  try {
    await navigator.clipboard.writeText(state.report.markdown);
    flash($("btnCopyMd"), "已复制 ✓");
  } catch {
    // 降级
    const ta = document.createElement("textarea");
    ta.value = state.report.markdown;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); flash($("btnCopyMd"), "已复制 ✓"); }
    catch { flash($("btnCopyMd"), "复制失败，请手动下载"); }
    document.body.removeChild(ta);
  }
}

/* ------------------------------------------------------------ AI 深度点评（流式） */
function renderStreaming(body, text) {
  body.innerHTML = mdToHtml(text);
  let host = body.lastElementChild;
  while (host && ["BLOCKQUOTE", "UL", "OL", "DIV"].includes(host.tagName)) {
    host = host.lastElementChild;
  }
  const cur = document.createElement("span");
  cur.className = "cursor";
  (host || body).appendChild(cur);
}

function markAIEngine(on) {
  const p = document.querySelector("#report .r-head p");
  if (!p) return;
  p.textContent = p.textContent.replace(/引擎：.*$/, "引擎：" + (on ? "规则引擎 + 大模型" : "本地规则引擎"));
}

function ensureAISection() {
  let sec = document.getElementById("aiSection");
  if (sec) { sec.remove(); }
  sec = document.createElement("div");
  sec.className = "section";
  sec.id = "aiSection";
  sec.innerHTML = `<div class="section-title"><h3>AI 深度点评</h3><span id="aiStatus">正在生成…</span></div>
    <div class="llm-box">
      <h4>◈ 资深 HR 视角 · 大模型实时输出</h4>
      <div class="md-body" id="aiBody"><span class="cursor"></span></div>
      <div class="ai-foot"><button class="ghost-btn" id="aiRetry" type="button">重新生成</button></div>
    </div>`;
  $("report").appendChild(sec);
  $("aiRetry").addEventListener("click", () => {
    if (state.aiPayload) streamAI(state.aiPayload);
  });
  return sec;
}

async function streamAI(payload) {
  const body = $("aiBody");
  const status = $("aiStatus");
  const retry = $("aiRetry");
  if (!body) return;
  renderStreaming(body, "");
  status.textContent = "正在生成…";
  status.style.color = "";
  retry.disabled = true;
  let acc = "";
  try {
    const res = await fetch("/api/llm/review/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j.error || `服务返回 ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, cut);
        buf = buf.slice(cut + 2);
        if (!block.startsWith("data:")) continue;
        const raw = block.slice(5).trim();
        if (raw === "[DONE]") {
          status.textContent = `已生成 · ${acc.length} 字`;
          body.innerHTML = mdToHtml(acc);
          retry.disabled = false;
          markAIEngine(true);
          return;
        }
        let json;
        try { json = JSON.parse(raw); } catch (e) { continue; }
        if (json.error) throw new Error(json.error);
        if (json.status) {
          status.textContent = json.status;
          continue;
        }
        if (json.delta) {
          acc += json.delta;
          renderStreaming(body, acc);
        }
      }
    }
    body.innerHTML = mdToHtml(acc);
    status.textContent = acc ? `已生成 · ${acc.length} 字` : "未返回内容";
    retry.disabled = false;
    if (acc) markAIEngine(true);
  } catch (err) {
    status.textContent = "生成失败，已保留本地规则引擎结论";
    status.style.color = "#d0451f";
    body.innerHTML = `<p class="ai-note">${esc(err.message)}</p>`;
    retry.disabled = false;
  }
}

/* ------------------------------------------------------------ 模型设置弹窗 */
function openModal(fromSwitch) {
  const cfg = state.llm || {};
  renderProviders(cfg.provider || "ark");
  $("llmBase").value = cfg.base_url || "";
  $("llmModel").value = cfg.model || "";
  $("llmKey").value = "";
  syncKeyField(cfg.provider);
  $("testResult").textContent = "";
  $("testResult").className = "test-result";
  $("llmModal").classList.remove("hidden");
  if (fromSwitch && !cfg.has_key && !cfg.keyless) setTimeout(() => $("llmKey").focus(), 120);
}

function closeModal() { $("llmModal").classList.add("hidden"); }

/* 免密钥通道：Key 输入框置灰并提示无需填写 */
function syncKeyField(providerId) {
  const free = providerId === "free" || providerId === "local";
  const local = providerId === "local";
  const input = $("llmKey");
  const cfg = state.llm || {};
  input.disabled = free;
  input.placeholder = local ? "本机 Ollama，无需填写" : (free ? "免密钥通道，无需填写" : "sk-... （留空表示不修改）");
  if (free) input.value = "";
  $("keyState").textContent = local
    ? "本地模型 · 无需填写"
    : (free ? "免密钥 · 无需填写" : (cfg.has_key ? `已保存 ${cfg.api_key_masked}` : "尚未配置"));
}

function renderProviders(active) {
  const list = (state.llm && state.llm.providers) || [];
  $("providerGrid").innerHTML = list.map((p) =>
    `<button type="button" data-id="${p.id}" class="${p.id === active ? "on" : ""}">${esc(p.name)}</button>`
  ).join("");
  $("providerGrid").querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      const p = list.find((x) => x.id === b.dataset.id);
      if (!p) return;
      $("providerGrid").querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      if (p.base_url) $("llmBase").value = p.base_url;
      if (p.model) $("llmModel").value = p.model;
      $("providerHint").textContent = p.hint || "";
      $("testResult").textContent = "";
      syncKeyField(p.id);
    });
  });
  const cur = list.find((p) => p.id === active);
  $("providerHint").textContent = cur ? cur.hint : "";
}

function modalPayload() {
  const active = document.querySelector("#providerGrid button.on");
  return {
    provider: active ? active.dataset.id : "custom",
    base_url: $("llmBase").value.trim(),
    model: $("llmModel").value.trim(),
    api_key: $("llmKey").value.trim(),
    enabled: true,
  };
}

async function testLLM() {
  const btn = $("btnTest");
  const out = $("testResult");
  btn.disabled = true;
  out.className = "test-result";
  out.textContent = "正在连接…";
  try {
    const res = await fetch("/api/llm/test", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(modalPayload()),
    });
    const j = await res.json();
    if (!j.ok) throw new Error(j.error || "连接失败");
    out.className = "test-result ok";
    out.textContent = `连接成功 · ${j.latency_ms}ms · ${j.model} · 回复「${j.reply}」`;
  } catch (err) {
    out.className = "test-result err";
    out.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
}

async function saveLLM() {
  const btn = $("btnSaveLLM");
  btn.disabled = true;
  try {
    const res = await fetch("/api/llm/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(modalPayload()),
    });
    const j = await res.json();
    if (!j.ok) throw new Error(j.error || "保存失败");
    state.llm = j;
    await loadLLM();
    closeModal();
    if (state.report) {
      $("llmHint").textContent = j.keyless ? "已连接 免密钥模型" : `已连接 ${j.model}`;
    }
  } catch (err) {
    $("testResult").className = "test-result err";
    $("testResult").textContent = err.message;
  } finally {
    btn.disabled = false;
  }
}


/* ------------------------------------------------------------ 主题（浅色 / 深色） */
function applyTheme(theme, persist) {
  const t = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  const btn = $("btnTheme");
  if (btn) {
    btn.title = t === "dark" ? "切换到浅色模式" : "切换到深色模式";
    btn.setAttribute("aria-label", btn.title);
  }
  if (persist) {
    try { localStorage.setItem("resume_theme", t); } catch (e) {}
  }
}

function toggleTheme() {
  const now = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  applyTheme(now, true);
  if (typeof renderJobMap === "function") setTimeout(renderJobMap, 60);
}

function initTheme() {
  const saved = document.documentElement.getAttribute("data-theme");
  applyTheme(saved === "dark" ? "dark" : "light", false);
}

/* ------------------------------------------------------------ 视图路由（导航 ↔ 界面） */
const VIEW_IDS = ["home", "diagnose", "report", "jobs", "map", "market"];
const VIEW_HASH = {
  home: "#/home", diagnose: "#/diagnose", report: "#/report",
  jobs: "#/jobs", map: "#/map", market: "#/market",
};
const LEGACY_HASH = {
  "#top": "home", "#formPanel": "diagnose", "#reportPanel": "report",
  "#jobsSection": "jobs", "#mapSection": "map", "#marketSection": "market",
};
const VIEW_TITLE = {
  home: "首页", diagnose: "简历诊断", report: "诊断报告",
  jobs: "上海岗位", map: "岗位地图", market: "上海行情",
};
const BASE_TITLE = "上海大学生 AI 简历智能分析 · 校招简历诊断";

function viewFromHash() {
  const raw = (location.hash || "").trim();
  const id = raw.replace(/^#\/?/, "");
  if (VIEW_IDS.includes(id)) return id;
  return LEGACY_HASH[raw] || "home";
}

function viewRootEls(view) {
  const map = {
    home: [".hero", ".home-extras"],
    diagnose: ["#formPanel"],
    report: ["#reportPanel"],
    jobs: ["#jobsSection"],
    map: ["#mapSection"],
    market: ["#marketSection"],
  };
  return (map[view] || []).map((s) => document.querySelector(s)).filter(Boolean);
}

function runViewHook(view) {
  if (view === "map") {
    // 地图与 ECharts 在 display:none 下尺寸为 0，切进来要重新测量一次
    setTimeout(() => {
      if (!mapState.data) return;
      if (!mapState.chart && window.echarts) renderJobMap();
      if (mapState.chart) mapState.chart.resize();
      if (streetState.map) streetState.map.invalidateSize();
    }, 80);
    setTimeout(() => {
      if (mapState.chart) mapState.chart.resize();
      if (streetState.map) streetState.map.invalidateSize();
    }, 460);
  }
}

function gotoView(view, opt) {
  const o = opt || {};
  if (!VIEW_IDS.includes(view)) view = "home";
  const prev = document.body.dataset.view || "";
  document.body.dataset.view = view;
  document.querySelectorAll("#nav a").forEach((a) => {
    a.classList.toggle("active", a.dataset.view === view);
    if (a.dataset.view === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (o.push !== false && location.hash !== VIEW_HASH[view]) {
    history.pushState({ view }, "", VIEW_HASH[view]);
  }
  document.title = view === "home" ? BASE_TITLE : `${VIEW_TITLE[view]} · 上海大学生 AI 简历诊断`;
  if (prev && prev !== view) {
    viewRootEls(view).forEach((el) => {
      el.classList.remove("view-in");
      void el.offsetWidth;
      el.classList.add("view-in");
    });
  }
  window.scrollTo({ top: o.keepScroll ? window.scrollY : 0, behavior: "auto" });
  runViewHook(view);
  return view;
}

function initNav() {
  document.querySelectorAll("#nav a").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      gotoView(a.dataset.view, { push: true });
    });
  });

  // 页面内所有 data-go 入口：首页四大卡片、热门检索、报告空态按钮、页脚
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-go]");
    if (!t || t.closest("#nav")) return;
    e.preventDefault();
    const view = t.dataset.go;
    if (t.dataset.search && view === "jobs") {
      $("jobIndustry").value = "";
      $("jobEdu").value = "";
      $("jobSalary").value = "";
      $("jobSearch").value = t.dataset.search;
      renderJobs();
    }
    gotoView(view, { push: true });
  });

  window.addEventListener("popstate", () => gotoView(viewFromHash(), { push: false }));
  window.addEventListener("hashchange", () => {
    const v = viewFromHash();
    if (v !== document.body.dataset.view) gotoView(v, { push: false });
  });

  gotoView(viewFromHash(), { push: false });
}

/* ------------------------------------------------------------ 上海专科岗位 */
const INDUSTRY_MAP = {
  "半导体": "半导体/集成电路",
  "电商运营": "电商/运营",
  "数据中心": "互联网/软件开发",
  "IT服务": "互联网/软件开发",
  "新能源": "新能源/智能制造",
  "电力/能源": "新能源/智能制造",
  "网络工程": "互联网/软件开发",
};

const jobState = { list: [], industries: [], favs: new Set(), favOnly: false };

function loadFavs() {
  try {
    const raw = JSON.parse(localStorage.getItem("resume_favs") || "[]");
    if (Array.isArray(raw)) raw.forEach((id) => jobState.favs.add(id));
  } catch (e) {}
}

function saveFavs() {
  try { localStorage.setItem("resume_favs", JSON.stringify([...jobState.favs])); } catch (e) {}
}

async function loadJobs() {
  const grid = $("jobGrid");
  try {
    const res = await fetch("/api/jobs");
    const data = await res.json();
    if (!res.ok || data.ok === false) throw new Error(data.error || "岗位加载失败");
    jobState.list = data.jobs || [];
    jobState.industries = data.industries || [];
    $("jobIndustry").innerHTML = '<option value="">全部方向</option>' +
      jobState.industries.map((i) => `<option value="${esc(i)}">${esc(i)}</option>`).join("");
    renderNetZone();
    jobState.meta = data;
    const chip = $("jobSource");
    if (chip) chip.textContent = data.source_label || "内置岗位样本";
    const cnt = $("mapJobsCount");
    if (cnt) cnt.textContent = jobState.list.length;
    $("jobsNote").innerHTML = `${esc(data.source_note)} <a href="${data.home}" target="_blank" rel="noopener">去猎聘看实时岗位 →</a>`;
    renderJobs();
  } catch (err) {
    grid.innerHTML = `<div class="jobs-empty">岗位加载失败：${esc(err.message)}</div>`;
  }
}

function renderNetZone() {
  const box = $("netZone");
  if (!box) return;
  const jobs = (jobState.list || []).filter((j) => j.industry === "网络工程");
  if (!jobs.length) { box.classList.add("hidden"); return; }
  const lo = Math.min(...jobs.map((j) => j.salary_min));
  const hi = Math.max(...jobs.map((j) => j.salary_max));
  const areas = [...new Set(jobs.map((j) => j.district.split("·")[0]))];
  const avg = Math.round(jobs.reduce((n, j) => n + (j.salary_min + j.salary_max) / 2, 0) / jobs.length);
  const fresh = jobs.filter((j) => j.exp.includes("经验不限") || j.exp.includes("1-3")).length;
  const certCount = jobs.filter((j) => /HCIA|HCNA|HCIP|CCNA|CCNP|认证/.test(
    [...(j.tags || []), ...(j.reqs || [])].join(" "))).length;
  const only = $("jobIndustry").value === "网络工程";
  box.innerHTML = `
    <div class="nz-art"><img src="/static/img/ind_network.jpg" alt="网络工程设备与线缆实拍"></div>
    <div class="nz-main">
      <span class="nz-badge">计算机网络方向 · 大专 / 本科</span>
      <h3>上海网络岗 ${jobs.length} 个，薪资 ${lo}–${hi}k</h3>
      <p>集中在 ${areas.slice(0, 4).join("、")} 等 ${areas.length} 个区；岗位多在运维、实施、售后与安全，学历卡得比开发松，认证书和动手能力。</p>
      <div class="nz-chips">
        <i>平均 ${avg}k</i><i>应届/1-3 年 ${fresh} 个</i><i>要求厂商认证 ${certCount} 个</i><i>${[...new Set(jobs.map((j) => j.edu))].join(" / ")}</i>
      </div>
    </div>
    <button class="nz-btn ${only ? "on" : ""}" id="btnNetOnly" type="button">${only ? "已筛选 · 取消" : "只看网络岗 →"}</button>`;
}

function bindNetZone() {
  const box = $("netZone");
  if (!box) return;
  box.addEventListener("click", (e) => {
    if (!e.target.closest("#btnNetOnly")) return;
    const sel = $("jobIndustry");
    sel.value = sel.value === "网络工程" ? "" : "网络工程";
    renderJobs();
    renderNetZone();
    $("jobGrid").scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function matchSalary(job, range) {
  if (!range) return true;
  const [lo, hi] = range.split("-").map(Number);
  return job.salary_max >= lo && job.salary_min <= hi;
}

function filteredJobs() {
  const kw = $("jobSearch").value.trim().toLowerCase();
  const ind = $("jobIndustry").value;
  const sal = $("jobSalary").value;
  const edu = $("jobEdu").value;
  const sort = $("jobSort").value;
  let list = jobState.list.filter((j) => {
    if (ind && j.industry !== ind) return false;
    if (edu && j.edu !== edu) return false;
    if (!matchSalary(j, sal)) return false;
    if (jobState.favOnly && !jobState.favs.has(j.id)) return false;
    if (!kw) return true;
    const hay = [j.title, j.company, j.district, j.industry, ...(j.tags || [])].join(" ").toLowerCase();
    return hay.includes(kw);
  });
  if (sort === "salary") list = list.slice().sort((a, b) => b.salary_max - a.salary_max || b.salary_min - a.salary_min);
  if (sort === "fresh") {
    const score = (j) => (j.exp.includes("经验不限") ? 0 : j.exp.includes("1年") || j.exp.includes("1-3") ? 1 : 2);
    list = list.slice().sort((a, b) => score(a) - score(b));
  }
  return list;
}

const IND_IMG = {
  "网络工程": "/static/img/ind_network.jpg",
  "数据中心": "/static/img/ind_datacenter.jpg",
  "半导体": "/static/img/ind_semiconductor.jpg",
  "软件开发": "/static/img/ind_software.jpg",
  "IT服务": "/static/img/ind_software.jpg",
  "电商运营": "/static/img/ind_ecommerce.jpg",
  "新能源": "/static/img/ind_newenergy.jpg",
  "电力/能源": "/static/img/ind_power.jpg",
  "金融科技": "/static/img/ind_fintech.jpg",
};

function jobCard(j) {
  const fav = jobState.favs.has(j.id);
  const extra = j.extra ? `<em>${esc(j.extra)}</em>` : "";
  return `<article class="job-card" data-id="${j.id}">
    <div class="job-thumb">
      <img src="${IND_IMG[j.industry] || "/static/img/ind_software.jpg"}" alt="${esc(j.industry)}行业实景" loading="lazy">
      <span class="jt-edu">${esc(j.edu)}</span>
    </div>
    <div class="job-top">
      <h4>${esc(j.title)}</h4>
      <button class="fav-btn ${fav ? "on" : ""}" data-fav="${j.id}" type="button" aria-label="收藏岗位" title="收藏">${fav ? "★" : "☆"}</button>
    </div>
    <div class="job-salary">${esc(j.salary)}${extra}</div>
    <div class="job-company">${esc(j.company)}</div>
    <div class="job-meta">${esc(j.district)} · ${esc(j.exp)} · ${esc(j.edu)} · ${esc(j.industry)}</div>
    <div class="job-tags">${(j.tags || []).map((t) => `<i>${esc(t)}</i>`).join("")}</div>
    <div class="job-actions">
      <button class="job-detail-btn" data-detail="${j.id}" type="button">查看职责与要求</button>
      <button class="job-jd-btn" data-jd="${j.id}" type="button">用这个 JD 诊断</button>
    </div>
    <div class="job-detail hidden" id="detail-${j.id}">
      <h5>岗位职责</h5>
      <ul>${(j.duties || []).map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
      <h5>任职要求</h5>
      <ul>${(j.reqs || []).map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
      <a href="${j.url}" target="_blank" rel="noopener">去猎聘看同类岗位 →</a>
      <button class="job-map-btn" data-map="${j.id}" type="button">在地图上查看位置</button>
    </div>
  </article>`;
}

function renderJobs() {
  const list = filteredJobs();
  const grid = $("jobGrid");
  grid.innerHTML = list.length
    ? list.map(jobCard).join("")
    : `<div class="jobs-empty">没有符合条件的岗位，换个关键词或放宽筛选试试。</div>`;
  $("jobTotal").textContent = list.length;
  $("favTotal").textContent = jobState.favs.size;
  $("btnFavOnly").classList.toggle("on", jobState.favOnly);
  $("btnFavOnly").textContent = jobState.favOnly ? "★ 已筛选收藏" : "☆ 只看收藏";
}

function toggleFav(id) {
  if (jobState.favs.has(id)) jobState.favs.delete(id);
  else jobState.favs.add(id);
  saveFavs();
  renderJobs();
}

function useJobJd(id) {
  const j = jobState.list.find((x) => x.id === id);
  if (!j) return;
  $("role").value = j.title.replace(/（.*?）/g, "").trim();
  const jd = `岗位职责：\n${(j.duties || []).map((d, i) => `${i + 1}. ${d}`).join("\n")}\n` +
    `任职要求：\n${(j.reqs || []).map((d, i) => `${i + 1}. ${d}`).join("\n")}\n` +
    `（来源：猎聘上海 · ${j.company} · ${j.salary}）`;
  $("jd").value = jd;
  const mapped = INDUSTRY_MAP[j.industry];
  if (mapped && [...$("industry").options].some((o) => o.value === mapped)) $("industry").value = mapped;
  gotoView("diagnose", { push: true });
  setTimeout(() => { flash($("jd")); }, 420);
}

function bindJobs() {
  $("jobSearch").addEventListener("input", renderJobs);
  $("jobIndustry").addEventListener("change", renderJobs);
  $("jobSalary").addEventListener("change", renderJobs);
  $("jobEdu").addEventListener("change", renderJobs);
  $("jobSort").addEventListener("change", renderJobs);
  $("btnFavOnly").addEventListener("click", () => {
    jobState.favOnly = !jobState.favOnly;
    renderJobs();
  });
  $("jobGrid").addEventListener("click", (e) => {
    const fav = e.target.closest("[data-fav]");
    if (fav) { toggleFav(fav.dataset.fav); return; }
    const jd = e.target.closest("[data-jd]");
    if (jd) { useJobJd(jd.dataset.jd); return; }
    const m = e.target.closest("[data-map]");
    if (m) {
      gotoView("map", { push: true });
      setTimeout(() => { showMapJob(m.dataset.map); }, 460);
      return;
    }
    const detail = e.target.closest("[data-detail]");
    if (detail) {
      const box = document.getElementById(`detail-${detail.dataset.detail}`);
      const open = box.classList.toggle("hidden");
      detail.textContent = open ? "查看职责与要求" : "收起职责";
    }
  });
}



/* ------------------------------------------------------------ 岗位地图（ECharts） */
const MAP_IND_COLORS = {
  "半导体": "#ff6a00",
  "数据中心": "#2b4eff",
  "IT服务": "#0ea5a5",
  "新能源": "#00a870",
  "电商运营": "#8b5cf6",
  "电力/能源": "#d4a017",
  "网络工程": "#c2255c",
  "软件开发": "#3b82f6",
  "金融科技": "#00b4d8",
};

const mapState = { chart: null, district: "", off: new Set(), data: null, mode: "district" };

function mapPalette() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  return {
    dark,
    area: dark ? "#151b28" : "#f2f4f9",
    areaHi: dark ? "#1f2a3d" : "#e6ecfa",
    border: dark ? "#2b3346" : "#dfe4ee",
    label: dark ? "#8d97a8" : "#7a7f88",
    text: dark ? "#e7eaf0" : "#222222",
    sub: dark ? "#aab3c2" : "#4d4d4d",
    card: dark ? "rgba(24,29,40,.96)" : "rgba(255,255,255,.97)",
    selArea: dark ? "rgba(255,106,0,.26)" : "#ffe4cd",
    selBorder: "#ff6a00",
  };
}

function mapJobs() {
  const jobs = (jobState.list || []).filter((j) => j.lng && j.lat);
  return mapState.district ? jobs.filter((j) => j.district_key === mapState.district) : jobs;
}

function renderMapBanner() {
  const jobs = (jobState.list || []).filter((j) => j.district_key);
  const districts = new Set(jobs.map((j) => j.district_key));
  const mids = jobs.map((j) => (j.salary_min + j.salary_max) / 2).sort((a, b) => a - b);
  const mid = mids.length ? (mids.length % 2 ? mids[(mids.length - 1) / 2] : (mids[mids.length / 2 - 1] + mids[mids.length / 2]) / 2) : 0;
  $("mapBannerStats").innerHTML = `
    <div><b>${jobs.length}<span>个</span></b><span class="k">${jobState.meta && jobState.meta.source === "import" ? "导入岗位" : "样本岗位"}</span></div>
    <div><b>${districts.size}<span>个</span></b><span class="k">覆盖区域</span></div>
    <div><b>${mid % 1 ? mid.toFixed(1) : mid}<span>k</span></b><span class="k">薪资中位</span></div>`;
}

function renderMapLegend() {
  const counts = {};
  (jobState.list || []).forEach((j) => { counts[j.industry] = (counts[j.industry] || 0) + 1; });
  $("mapLegend").innerHTML = Object.keys(counts).map((ind) => `
    <span class="lg-chip ${mapState.off.has(ind) ? "off" : ""}" data-ind="${esc(ind)}">
      <i style="background:${MAP_IND_COLORS[ind] || "#888"}"></i><b>${esc(ind)}</b>${counts[ind]}
    </span>`).join("");
}

function renderMapRank() {
  const jobs = jobState.list || [];
  const dist = {};
  jobs.forEach((j) => { if (!j.district_key) return; dist[j.district_key] = (dist[j.district_key] || 0) + 1; });
  const rows = Object.entries(dist).sort((a, b) => b[1] - a[1]).slice(0, 9);
  const max = rows.length ? rows[0][1] : 1;
  $("mapRank").innerHTML = `<h4>区域岗位数<em>点一行筛选</em></h4>` + rows.map(([name, n], i) => `
    <div class="rk-row" data-dist="${esc(name)}" style="${mapState.district === name ? "font-weight:700" : ""}">
      <i>${i + 1}</i><span style="width:70px">${esc(name.replace(/新区$/, "").replace(/区$/, ""))}</span>
      <span class="bar"><span style="width:${Math.round(n / max * 100)}%"></span></span>
      <b>${n}</b>
    </div>`).join("");
}

function showMapJob(id) {
  const j = (jobState.list || []).find((x) => x.id === id);
  if (!j) return;
  const box = $("mapDetail");
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="md-top">
      <h4>${esc(j.title)}</h4>
      <button class="md-close" type="button" aria-label="关闭">×</button>
    </div>
    <p class="md-co">${esc(j.company)}</p>
    <div class="md-meta">
      <span class="pay">${esc(j.salary)}${j.extra ? " " + esc(j.extra) : ""}</span>
      <span>${esc(j.district)}${j.area ? " · " + esc(j.area) : ""}</span>
      <span>${esc(j.exp)}</span><span>${esc(j.edu)}</span><span>${esc(j.industry)}</span>
    </div>
    <p class="md-line"><b>职责：</b>${esc((j.duties || [])[0] || "")}</p>
    <p class="md-line"><b>要求：</b>${esc((j.reqs || [])[0] || "")}</p>
    <div class="md-actions">
      <a class="go" href="${esc(j.url)}" target="_blank" rel="noopener">去猎聘看原职位</a>
      <button type="button" data-jd="${esc(j.id)}">用它诊断简历</button>
    </div>`;
  if (window.innerWidth <= 1000) box.scrollIntoView({ behavior: "smooth", block: "center" });
}

function selectDistrict(name) {
  const next = mapState.district === name ? "" : name;
  mapState.district = next;
  renderDistrictPanel();
  renderMapRank();
  renderJobMap();
  if (mapState.mode === "street") {
    renderStreetJobs();
    if (next) flyToDistrict(next);
  }
  if (mapState.chart) {
    try {
      if (next) mapState.chart.dispatchAction({ type: "geoSelect", geoIndex: 0, name: next });
      else mapState.chart.dispatchAction({ type: "geoUnSelect", geoIndex: 0 });
    } catch (e) {}
  }
  if (next) $("mapDist").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function renderDistrictPanel() {
  const box = $("mapDist");
  const name = mapState.district;
  if (!name) { box.classList.add("hidden"); box.innerHTML = ""; return; }
  const jobs = (jobState.list || []).filter((j) => j.district_key === name)
    .sort((a, b) => b.salary_max - a.salary_max);
  const empty = jobs.length === 0;
  const lo = empty ? 0 : Math.min(...jobs.map((j) => j.salary_min));
  const hi = empty ? 0 : Math.max(...jobs.map((j) => j.salary_max));
  const inds = [...new Set(jobs.map((j) => j.industry))];
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="dist-head">
      <div>
        <h4>${esc(name)}<em>${jobs.length} 个岗位</em></h4>
        <p>${empty ? "该区暂无样本岗位" : esc(inds.join(" · ")) + " · " + lo + "–" + hi + "k"}</p>
      </div>
      <button class="dist-clear" type="button">看全部</button>
    </div>
    ${empty ? '<p class="dist-empty">这批样本岗位集中在浦东、徐汇、宝山，可点这 3 个区看看；也可以去猎聘搜该区实时岗位。</p>' : `<ul class="dist-jobs">
      ${jobs.map((j, i) => `
        <li data-id="${esc(j.id)}" style="animation-delay:${i * 55}ms">
          <div class="dj-top"><b>${esc(j.title)}</b><em>${esc(j.salary)}</em></div>
          <p>${esc(j.area || j.district)} · ${esc(j.exp)} · ${esc(j.industry)}</p>
          <i class="dj-dot" style="background:${MAP_IND_COLORS[j.industry] || "#888"}"></i>
        </li>`).join("")}
    </ul>`}`;
}

function renderJobMap() {
  if (!window.echarts || !mapState.data) return;
  const el = $("jobMap");
  if (!el) return;
  const c = mapPalette();
  if (!mapState.chart) {
    mapState.chart = echarts.init(el, null, { renderer: "canvas" });
    mapState.chart.on("click", (p) => {
      if (p.seriesType === "scatter" && p.data && p.data.id) return showMapJob(p.data.id);
      if (p.seriesType === "map" && p.name) return selectDistrict(p.name);
    });
    window.addEventListener("resize", () => mapState.chart && mapState.chart.resize());
  }

  const all = jobState.list || [];
  const distCount = {};
  all.forEach((j) => { if (j.district_key) distCount[j.district_key] = (distCount[j.district_key] || 0) + 1; });
  const mapData = Object.entries(distCount).map(([name, value]) => ({ name, value }));

  const shown = mapJobs().filter((j) => !mapState.off.has(j.industry));
  const points = shown.map((j) => ({
    id: j.id, name: j.title, value: [j.lng, j.lat],
    salary: j.salary, company: j.company, district: j.district, area: j.area || "",
    industry: j.industry,
    symbolSize: Math.max(13, Math.min(30, 7 + (j.salary_max - 5) * 1.35)),
    itemStyle: { color: MAP_IND_COLORS[j.industry] || "#888" },
  }));

  mapState.chart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      backgroundColor: c.card,
      borderColor: c.border,
      padding: [9, 12],
      textStyle: { color: c.text, fontSize: 12 },
      extraCssText: "box-shadow:0 8px 24px rgba(13,13,43,.18);border-radius:8px;",
      formatter: (p) => {
        if (p.seriesType === "scatter") {
          const d = p.data;
          return `<div style="font-weight:700;margin-bottom:3px;max-width:230px">${d.name}</div>
            <div style="color:#ff6a00;font-weight:700">${d.salary}</div>
            <div style="opacity:.75;margin-top:2px">${d.company}</div>
            <div style="opacity:.6;font-size:11px;margin-top:2px">${d.district}${d.area ? " · " + d.area : ""} · ${d.industry}</div>
            <div style="opacity:.5;font-size:11px;margin-top:4px">点击查看详情</div>`;
        }
        if (p.seriesType === "map") return `${p.name}：${p.value || 0} 个岗位`;
        return "";
      },
    },
    geo: {
      map: "shanghai",
      roam: true,
      zoom: 1.32,
      scaleLimit: { min: 0.9, max: 8 },
      itemStyle: { areaColor: c.area, borderColor: c.border, borderWidth: 1 },
      emphasis: { itemStyle: { areaColor: c.areaHi }, label: { color: c.text } },
      regions: mapState.district ? [{
        name: mapState.district,
        itemStyle: { areaColor: c.selArea, borderColor: c.selBorder, borderWidth: 1.6, shadowBlur: 12, shadowColor: "rgba(255,106,0,.35)" },
        label: { color: c.text, fontWeight: "bold" },
      }] : [],
      select: { itemStyle: { areaColor: c.areaHi }, label: { color: c.text } },
      label: { show: window.innerWidth > 680, fontSize: 10, color: c.label },
      selectedMode: "single",
      layoutCenter: ["50%", "46%"],
      layoutSize: "106%",
    },
    series: [
      {
        name: "岗位数",
        type: "map",
        geoIndex: 0,
        data: mapData,
      },
      {
        name: "岗位位置",
        type: "scatter",
        coordinateSystem: "geo",
        geoIndex: 0,
        data: points,
        symbol: "circle",
        itemStyle: { borderColor: "#fff", borderWidth: 1.5, shadowBlur: 8, shadowColor: "rgba(13,13,43,.28)" },
        emphasis: { scale: 1.25, itemStyle: { borderWidth: 2 } },
        label: { show: false },
        zlevel: 2,
      },
      ...(mapState.district ? [{
        name: "区域高亮",
        type: "effectScatter",
        coordinateSystem: "geo",
        geoIndex: 0,
        data: points.map((p) => ({ ...p })),
        symbolSize: (v, p) => p.symbolSize + 4,
        rippleEffect: { brushType: "stroke", scale: 3.6, period: 3.2, number: 3 },
        itemStyle: { color: "#ff6a00", shadowBlur: 12, shadowColor: "rgba(255,106,0,.45)" },
        emphasis: { scale: 1.1 },
        tooltip: { show: false },
        zlevel: 3,
        silent: true,
      }] : []),
    ],
  }, true);

  mapState.chart.resize();
}

function initJobMap() {
  if (!window.echarts) return;
  fetch("/static/geo/shanghai.json")
    .then((r) => r.json())
    .then((geo) => {
      echarts.registerMap("shanghai", geo);
      mapState.data = geo;
      renderMapBanner();
      renderMapLegend();
      renderMapRank();
      renderJobMap();
      bindMapUi();
      bindStreetUi();
      setMapMode("district", true);
    })
    .catch(() => {
      const el = $("jobMap");
      if (el) el.innerHTML = '<p style="padding:40px;color:#7a7f88">地图数据加载失败，请确认 static/geo/shanghai.json 存在。</p>';
    });
}

function bindMapUi() {
  $("mapLegend").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-ind]");
    if (!chip) return;
    const ind = chip.dataset.ind;
    if (mapState.off.has(ind)) mapState.off.delete(ind);
    else mapState.off.add(ind);
    renderMapLegend();
    renderJobMap();
    renderStreetJobs();
  });
  $("mapRank").addEventListener("click", (e) => {
    const row = e.target.closest("[data-dist]");
    if (!row) return;
    selectDistrict(row.dataset.dist);
  });
  $("mapDist").addEventListener("click", (e) => {
    if (e.target.closest(".dist-clear")) return selectDistrict(mapState.district);
    const li = e.target.closest("[data-id]");
    if (li) showMapJob(li.dataset.id);
  });
  $("mapDetail").addEventListener("click", (e) => {
    if (e.target.closest(".md-close")) { $("mapDetail").classList.add("hidden"); return; }
    const jd = e.target.closest("[data-jd]");
    if (jd) useJobJd(jd.dataset.jd);
  });
}

/* ------------------------------------------------------------ 街道视图（Leaflet + 高德路网底图） */
const streetState = { map: null, tiles: null, jobsLayer: null, distLayer: null, ready: false, tileErr: 0, tipShown: false };

function districtBounds(geo) {
  const out = {};
  (geo.features || []).forEach((f) => {
    const name = f.properties && (f.properties.name || f.properties.NAME);
    if (!name) return;
    let minx = 180, miny = 90, maxx = -180, maxy = -90;
    const walk = (c) => {
      if (typeof c[0] === "number") {
        if (c[0] < minx) minx = c[0];
        if (c[0] > maxx) maxx = c[0];
        if (c[1] < miny) miny = c[1];
        if (c[1] > maxy) maxy = c[1];
        return;
      }
      c.forEach(walk);
    };
    walk(f.geometry.coordinates);
    if (minx < maxx) out[name] = [[miny, minx], [maxy, maxx]];
  });
  return out;
}

function initStreetMap() {
  if (streetState.ready || !window.L) return;
  const el = $("streetMap");
  if (!el) return;
  const map = L.map(el, {
    center: [31.2304, 121.4737], zoom: 11, minZoom: 9, maxZoom: 18,
    zoomControl: true, attributionControl: true, preferCanvas: true,
  });
  const tiles = L.tileLayer("https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}", {
    subdomains: ["1", "2", "3", "4"], maxZoom: 18, minZoom: 9,
    attribution: '底图 © <a href="https://www.amap.com/" target="_blank" rel="noopener">高德地图</a> · 岗位数据整理自猎聘上海',
  });
  tiles.on("tileerror", () => {
    streetState.tileErr += 1;
    if (streetState.tileErr >= 6 && !streetState.tipShown) {
      streetState.tipShown = true;
      const tip = $("mapTip");
      if (tip) tip.innerHTML = "底图瓦片加载受限时，气泡与区界仍可正常交互；可回到「区县视图」查看分布。";
    }
  });
  tiles.addTo(map);
  streetState.map = map;
  streetState.tiles = tiles;
  streetState.bounds = mapState.data ? districtBounds(mapState.data) : {};

  if (mapState.data && window.L.geoJSON) {
    const layer = L.geoJSON(mapState.data, {
      style: () => ({ color: "#ff6a00", weight: 1, opacity: 0.35, fillColor: "#ff6a00", fillOpacity: 0.02, dashArray: "3 3" }),
      onEachFeature: (f, l) => {
        const name = f.properties && (f.properties.name || "");
        if (!name) return;
        l.bindTooltip(name + " · 点击看该区岗位", { sticky: true, direction: "top", className: "leaflet-dist-tip" });
        l.on("click", () => selectDistrict(name));
      },
    }).addTo(map);
    streetState.distLayer = layer;
    layer.eachLayer((l) => {
      const name = l.feature && l.feature.properties && l.feature.properties.name;
      if (name) l._distName = name;
    });
  }

  streetState.jobsLayer = L.layerGroup().addTo(map);
  renderStreetJobs();
  streetState.ready = true;
  setTimeout(() => {
    map.invalidateSize();
    if (mapState.district) flyToDistrict(mapState.district);
    else map.setView([31.215, 121.455], 11, { animate: false });
  }, 160);
  window.addEventListener("resize", () => streetState.map && streetState.map.invalidateSize());
}

function streetMarkerIcon(j, active) {
  const color = MAP_IND_COLORS[j.industry] || "#888";
  const size = Math.max(12, Math.min(26, 8 + (j.salary_max - 5) * 1.2));
  return L.divIcon({
    className: "jm-icon",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<span class="jm-dot${active ? " jm-active" : ""}" style="--c:${color};width:${size}px;height:${size}px"></span>`,
  });
}

function streetPopupHtml(j) {
  return `<div class="jm-pop">
    <b>${esc(j.title)}</b>
    <div class="jp-pay">${esc(j.salary)}${j.extra ? " " + esc(j.extra) : ""}</div>
    <div class="jp-co">${esc(j.company)}</div>
    <div class="jp-meta">${esc(j.district)}${j.area ? " · " + esc(j.area) : ""} · ${esc(j.exp)} · ${esc(j.edu)}</div>
    <div class="jp-acts">
      <button type="button" data-jid="${esc(j.id)}">看岗位详情</button>
      <a href="${esc(j.url)}" target="_blank" rel="noopener">猎聘原页</a>
    </div>
  </div>`;
}

function renderStreetJobs() {
  if (!streetState.ready || !streetState.jobsLayer) return;
  streetState.jobsLayer.clearLayers();
  const jobs = (jobState.list || []).filter((j) => j.lng && j.lat && !mapState.off.has(j.industry))
    .filter((j) => !mapState.district || j.district_key === mapState.district);
  jobs.forEach((j) => {
    const m = L.marker([j.lat, j.lng], { icon: streetMarkerIcon(j, !!mapState.district), riseOnHover: true });
    m.bindPopup(streetPopupHtml(j), { maxWidth: 260, closeButton: true, className: "jm-popup" });
    m.on("mouseover", () => m.openPopup());
    streetState.jobsLayer.addLayer(m);
  });
  // 区界高亮
  if (streetState.distLayer) {
    streetState.distLayer.eachLayer((l) => {
      const on = mapState.district && l._distName === mapState.district;
      l.setStyle(on
        ? { color: "#ff6a00", weight: 2.2, opacity: 0.95, fillColor: "#ff6a00", fillOpacity: 0.12, dashArray: null }
        : { color: "#ff6a00", weight: 1, opacity: 0.3, fillColor: "#ff6a00", fillOpacity: 0.02, dashArray: "3 3" });
    });
  }
}

function flyToDistrict(name) {
  if (!streetState.map) return;
  const b = (streetState.bounds || {})[name];
  if (!b) { streetState.map.flyTo([31.2304, 121.4737], 11, { duration: 0.6 }); return; }
  const [[miny, minx], [maxy, maxx]] = b;
  const span = Math.max(maxx - minx, maxy - miny);
  const zoom = span > 0.45 ? 11.3 : span > 0.22 ? 11.8 : 12.4;
  streetState.map.flyTo([(miny + maxy) / 2, (minx + maxx) / 2], zoom, { duration: 0.85 });
}

function setMapMode(mode, silent) {
  const next = mode === "street" ? "street" : "district";
  mapState.mode = next;
  const districtEl = $("jobMap"), streetEl = $("streetMap");
  document.querySelectorAll("#mapModes .mm-btn").forEach((b) => {
    const on = b.dataset.mode === next;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", on ? "true" : "false");
  });
  if (next === "street") {
    if (districtEl) districtEl.classList.add("hidden");
    if (streetEl) streetEl.classList.remove("hidden");
    initStreetMap();
    if (streetState.map) setTimeout(() => streetState.map.invalidateSize(), 80);
    renderStreetJobs();
    if (mapState.district) flyToDistrict(mapState.district);
    const tip = $("mapTip");
    if (tip) tip.innerHTML = "拖动 / 滚轮缩放看街道与路名 · 点气泡看职位 · <b>点区界 / 排行行看该区全部岗位</b>";
  } else {
    if (streetEl) streetEl.classList.add("hidden");
    if (districtEl) districtEl.classList.remove("hidden");
    const tip = $("mapTip");
    if (tip) tip.innerHTML = "滚轮缩放 / 拖动平移 · 点气泡看职位 · <b>点区域看该区全部岗位</b>";
    renderJobMap();
    if (mapState.chart) setTimeout(() => mapState.chart.resize(), 80);
    if (!silent && mapState.district) flyToDistrict(mapState.district);
  }
}

function bindStreetUi() {
  const box = $("mapModes");
  if (box && !box.dataset.bound) {
    box.dataset.bound = "1";
    box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-mode]");
      if (b) setMapMode(b.dataset.mode);
    });
  }
  const el = $("streetMap");
  if (el && !el.dataset.bound) {
    el.dataset.bound = "1";
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-jid]");
      if (!b) return;
      if (streetState.map) streetState.map.closePopup();
      showMapJob(b.dataset.jid);
    });
  }
}

/* ------------------------------------------------------------ 简历文件上传 */
const UPLOAD_EXT = ["pdf", "docx", "txt", "md", "markdown"];
const UPLOAD_MAX = 10 * 1024 * 1024;

function upMsg(text, kind) {
  const box = $("upMsg");
  if (!text) { box.className = "up-msg hidden"; box.textContent = ""; return; }
  box.className = `up-msg ${kind || ""}`.trim();
  box.textContent = text;
}

function upBusy(on) {
  $("uploadBox").classList.toggle("busy", !!on);
}

function showUploaded(meta) {
  $("upEmpty").classList.add("hidden");
  $("upRow").classList.remove("hidden");
  $("upType").textContent = (meta.format || meta.ext || "FILE").slice(0, 4).toUpperCase();
  $("upName").textContent = meta.filename;
  const bits = [`${meta.chars} 字`];
  if (meta.pages) bits.push(`${meta.pages} 页`);
  bits.push("已填入下方文本框");
  $("upInfo").textContent = bits.join(" · ");
}

function resetUpload(keepText) {
  $("resumeFile").value = "";
  $("upEmpty").classList.remove("hidden");
  $("upRow").classList.add("hidden");
  upMsg("");
  if (!keepText) $("resume").value = "";
}

async function uploadResume(file) {
  if (!file) return;
  const ext = (file.name.split(".").pop() || "").toLowerCase();
  if (!UPLOAD_EXT.includes(ext)) {
    const legacy = { doc: "老版 Word（.doc）", wps: "WPS 文字", pages: "Pages" };
    upMsg(legacy[ext]
      ? `暂不支持${legacy[ext]}，请另存为 .docx 或 PDF 再上传。`
      : "只支持 PDF / DOCX / TXT / MD，其他格式请先另存。", "err");
    return;
  }
  if (file.size > UPLOAD_MAX) {
    upMsg(`文件 ${(file.size / 1024 / 1024).toFixed(1)}MB，超过 10MB，请压缩后再传。`, "err");
    return;
  }

  upBusy(true);
  upMsg("正在解析文件…", "");
  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/resume/parse", { method: "POST", body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) throw new Error(data.error || `解析失败（${res.status}）`);

    const existing = $("resume").value.trim();
    if (existing && existing !== data.text && !confirm("文本框里已有内容，用上传的简历替换吗？")) {
      upMsg("已取消替换，原内容保留。", "warn");
      return;
    }
    $("resume").value = data.text;
    if (data.hints && data.hints.degree) $("degree").value = data.hints.degree;
    showUploaded(data);
    if (data.warning) upMsg(data.warning, "warn");
    else upMsg(`解析完成：${data.chars} 字${data.pages ? ` · ${data.pages} 页` : ""}，可直接点「开始诊断」。`, "ok");
    flash($("resume"));
  } catch (err) {
    upMsg(err.message, "err");
  } finally {
    upBusy(false);
  }
}

function bindUpload() {
  const box = $("uploadBox");
  const input = $("resumeFile");
  $("btnPick").addEventListener("click", (e) => { e.stopPropagation(); input.click(); });
  box.addEventListener("click", () => { if (!upStateBusy()) input.click(); });
  input.addEventListener("change", () => uploadResume(input.files[0]));

  ["dragenter", "dragover"].forEach((ev) => box.addEventListener(ev, (e) => {
    e.preventDefault(); box.classList.add("drag");
  }));
  ["dragleave", "dragend"].forEach((ev) => box.addEventListener(ev, () => box.classList.remove("drag")));
  box.addEventListener("drop", (e) => {
    e.preventDefault();
    box.classList.remove("drag");
    const f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) uploadResume(f);
  });
  $("upClear").addEventListener("click", (e) => {
    e.stopPropagation();
    resetUpload(true);          // 只清文件状态，保留已解析的文字
    upMsg("已移除文件，文本框内容保留。", "warn");
  });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => e.preventDefault());
}

function upStateBusy() {
  return $("uploadBox").classList.contains("busy");
}

/* ------------------------------------------------------------ 启动 */
function quickStart() {
  const v = $("quickRole").value.trim();
  if (v) $("role").value = v;
  if (!$("resume").value.trim()) {
    gotoView("diagnose", { push: true });
    setTimeout(() => { $("resume").focus(); flash($("resume")); }, 380);
    return;
  }
  $("form").requestSubmit();
}

document.addEventListener("DOMContentLoaded", () => {
  init();
  $("btnDemo").addEventListener("click", fillDemo);
  const demoRun = $("btnDemoRun");
  if (demoRun) demoRun.addEventListener("click", () => {
    gotoView("diagnose", { push: true });
    fillDemo();
    setTimeout(() => $("form").requestSubmit(), 300);
  });
  $("form").addEventListener("submit", submit);
  $("quickGo").addEventListener("click", quickStart);
  $("btnModel").addEventListener("click", openModal);
  $("modalClose").addEventListener("click", closeModal);
  document.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", closeModal));
  $("btnTest").addEventListener("click", testLLM);
  $("btnSaveLLM").addEventListener("click", saveLLM);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });
  $("quickRole").addEventListener("keydown", (e) => { if (e.key === "Enter") quickStart(); });
  initTheme();
  $("btnTheme").addEventListener("click", toggleTheme);
  initNav();
  loadFavs();
  bindJobs();
  bindNetZone();
  loadJobs().then(initJobMap);
  bindUpload();
  document.querySelectorAll(".quick-tags button").forEach((b) => {
    b.addEventListener("click", () => { $("quickRole").value = b.dataset.role; quickStart(); });
  });
  document.querySelectorAll(".quick-tabs span").forEach((tab, i) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".quick-tabs span").forEach((x) => x.classList.toggle("on", x === tab));
      gotoView(i === 0 ? "diagnose" : "market", { push: true });
    });
  });
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("form").requestSubmit();
  });
});

/* ------------------------------------------------------------ AI 求职对话 */
const chatState = { history: [], busy: false, booted: false, engine: "local" };

function chatProfile() {
  const c = collect();
  const r = state.report;
  return {
    school: c.school, major: c.major, degree: c.degree,
    role: c.target_role, industry: c.target_industry,
    jd: c.jd, resume: c.resume.slice(0, 3000),
    report: r ? { score: r.score, percentile: (r.percentile || {}).label || "", flaws: r.diagnosis ? r.diagnosis.all_flaws : [] } : null,
  };
}

function chatAdd(role, text) {
  const row = document.createElement("div");
  row.className = "msg " + role;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  if (role === "user") bubble.textContent = text;
  else bubble.innerHTML = text;
  row.appendChild(bubble);
  $("chatLog").appendChild(row);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
  return bubble;
}

function chatSay(text) {
  chatAdd("bot", mdToHtml(text));
}

function chatTyping() {
  const b = chatAdd("bot", '<span class="typing"><i></i><i></i><i></i></span>');
  return b;
}

function chatNearBottom() {
  const el = $("chatLog");
  return el.scrollHeight - el.scrollTop - el.clientHeight < 80;
}

function setChatEngine(engine) {
  chatState.engine = engine;
  const el = $("chatEngine");
  const cooling = state.llm && state.llm.ready && state.llm.provider === "free";
  el.textContent = engine === "llm" ? "大模型在线 · 结合你的简历作答"
    : cooling ? "免费大模型冷却中 · 先用本地规则，约 45 秒后自动恢复"
    : "本地规则 · 可离线使用";
  el.style.color = (engine === "llm") ? "#8ef0c4" : "rgba(255,255,255,.62)";
}

async function chatSend(text) {
  const msg = (text || $("chatInput").value).trim();
  if (!msg || chatState.busy) return;
  $("chatInput").value = "";
  $("chatInput").style.height = "auto";
  chatState.busy = true;
  $("chatSend").disabled = true;

  chatAdd("user", msg);
  chatState.history.push({ role: "user", content: msg });
  const bubble = chatTyping();
  let acc = "";

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, history: chatState.history.slice(-6), profile: chatProfile() }),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j.error || `服务返回 ${res.status}`);
    }
    const reader = res.body.getReader();
    const dec = new TextDecoder("utf-8");
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let cut;
      while ((cut = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, cut).trim();
        buf = buf.slice(cut + 2);
        if (!block.startsWith("data:")) continue;
        const raw = block.slice(5).trim();
        if (!raw) continue;
        let j;
        try { j = JSON.parse(raw); } catch (e) { continue; }
        if (j.error) throw new Error(j.error);
        if (j.delta) {
          const stick = chatNearBottom();
          acc += j.delta;
          bubble.innerHTML = mdToHtml(acc) + '<span class="cursor"></span>';
          if (stick) $("chatLog").scrollTop = $("chatLog").scrollHeight;
        }
        if (j.done) setChatEngine(j.engine || "local");
      }
    }
    bubble.innerHTML = mdToHtml(acc || "（没有拿到内容，请再试一次）");
    if (acc) chatState.history.push({ role: "assistant", content: acc });
  } catch (err) {
    bubble.innerHTML = `<p style="color:#d0451f">连接失败：${esc(err.message)}</p>
      <p>可以先用页面里的「简历诊断」「上海岗位」功能，或检查服务是否在运行。</p>`;
  } finally {
    chatState.busy = false;
    $("chatSend").disabled = false;
    $("chatLog").scrollTop = $("chatLog").scrollHeight;
  }
}

function chatGreet() {
  if (chatState.history.length) return;
  const c = collect();
  const r = state.report;
  let g = "我是你的上海校招求职顾问。可以直接问我：**大专能投什么岗**、**这份简历哪里有硬伤**、**面试怎么答**。";
  if (c.target_role) g += `\n\n你现在的目标岗位是 **${c.target_role}**${c.degree ? `（${c.degree}）` : ""}，我会按上海市场标准给建议。`;
  if (r) g += `\n\n当前诊断得分 **${r.score} / 100**（${(r.percentile || {}).label || "—"}），可以从硬伤开始聊。`;
  chatSay(g);
}

async function initChat() {
  const open = () => {
    $("chatPanel").classList.remove("hidden");
    $("chatFab").classList.add("hide");
    chatGreet();
    setTimeout(() => $("chatInput").focus(), 120);
  };
  const close = () => {
    $("chatPanel").classList.add("hidden");
    $("chatFab").classList.remove("hide");
  };

  $("chatFab").addEventListener("click", open);
  $("chatClose").addEventListener("click", close);
  $("chatClear").addEventListener("click", () => {
    chatState.history = [];
    $("chatLog").innerHTML = "";
    chatGreet();
  });
  $("chatSend").addEventListener("click", () => chatSend());
  $("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); chatSend(); }
  });
  $("chatInput").addEventListener("input", (e) => {
    e.target.style.height = "auto";
    e.target.style.height = Math.min(96, e.target.scrollHeight) + "px";
  });
  document.querySelectorAll("#chatQuick button").forEach((b) => {
    b.addEventListener("click", () => chatSend(b.dataset.q));
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("chatPanel").classList.contains("hidden")) close();
  });

  try {
    const h = await fetch("/api/health").then((r) => r.json());
    setChatEngine(h.llm ? "llm" : "local");
  } catch (e) { /* 忽略 */ }
}

document.addEventListener("DOMContentLoaded", initChat);

