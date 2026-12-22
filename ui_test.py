# -*- coding: utf-8 -*-
"""浏览器端到端测试：导航联动 / 岗位筛选 / 深色模式 / 诊断流程"""
import asyncio, json, os, sys, tempfile
from playwright.async_api import async_playwright

BASE = os.getenv("BASE", "http://127.0.0.1:8000")
OUT = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.abspath(__file__))
results = []

def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))

async def main():
    async with async_playwright() as p:
        exe = os.getenv("CHROME_PATH") or ("/usr/local/bin/chromium" if os.path.exists("/usr/local/bin/chromium") else "")
        if exe and os.path.exists(exe):
            browser = await p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        else:
            # Windows / macOS：直接用本机已安装的 Chrome，无需下载浏览器
            browser = await p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        page = await browser.new_page(viewport={"width": 1440, "height": 950}, device_scale_factor=1.5)
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(BASE + "/#/diagnose", wait_until="networkidle")
        await page.wait_for_timeout(600)

        # 0. 简历文件上传（PDF）
        await page.set_input_files("#resumeFile", os.path.join(PROJ, "samples", "示例简历_数据分析.pdf"))
        await page.wait_for_selector("#upRow:not(.hidden)", timeout=20000)
        await page.wait_for_timeout(400)
        resume_val = await page.input_value("#resume")
        up_info = await page.inner_text("#upInfo")
        check("上传 PDF 自动填入简历", ("上海大学" in resume_val and len(resume_val) > 100), f"{len(resume_val)} 字 | {up_info}")
        check("上传后显示文件信息", ("字" in up_info and "PDF" in (await page.inner_text("#upType"))), up_info)

        # 0.1 老版 .doc 应给出中文提示
        bad = os.path.join(tempfile.gettempdir(), "old_resume.doc")
        with open(bad, "wb") as f:
            f.write(b"\xd0\xcf\x11\xe0")
        await page.set_input_files("#resumeFile", bad)
        await page.wait_for_timeout(600)
        msg = await page.inner_text("#upMsg")
        check("不支持格式给出中文提示", "docx" in msg, msg)

        # 0.2 移除文件但保留文字
        await page.click("#upClear")
        await page.wait_for_timeout(300)
        kept = await page.input_value("#resume")
        empty_visible = await page.eval_on_selector("#upEmpty", "el=>!el.classList.contains('hidden')")
        check("移除文件后保留已解析文字", empty_visible and len(kept) > 100, f"{len(kept)} 字")

        # 1. 导航 ↔ 界面：点导航切界面（不再是一条长页滚动）
        nav = await page.eval_on_selector_all("#nav a", "els=>els.map(e=>[e.dataset.view,e.dataset.nav,e.textContent.trim()])")
        check("导航共 6 项", len(nav) == 6, json.dumps([n[2] for n in nav], ensure_ascii=False))
        EXPECT = {"home": [".hero", ".home-extras"], "diagnose": ["#formPanel"], "report": ["#reportPanel"],
                  "jobs": ["#jobsSection"], "map": ["#mapSection"], "market": ["#marketSection"]}
        ALL_BLOCKS = [".hero", ".home-extras", "#formPanel", "#reportPanel", "#jobsSection", "#mapSection", "#marketSection"]
        for view, nav_id, label in nav:
            await page.click(f'#nav a[data-view="{view}"]')
            await page.wait_for_timeout(650)
            vis = await page.evaluate(
                "(sels)=>sels.map(s=>{const el=document.querySelector(s);return !!el && el.getClientRects().length>0;})",
                ALL_BLOCKS)
            shown = all(vis[ALL_BLOCKS.index(s)] for s in EXPECT[view])
            others = all(not vis[i] for i, sel in enumerate(ALL_BLOCKS) if sel not in EXPECT[view])
            active = await page.eval_on_selector("#nav a.active", "el=>el.dataset.view")
            hash_ok = await page.evaluate("location.hash") == "#/" + view
            y = await page.evaluate("window.scrollY")
            check(f"导航「{label}」切到对应界面", shown and others and active == view and hash_ok and y <= 4,
                  f"shown={shown} others_hidden={others} active={active} hash=#/{view} y={y}")

        # 1.1 首页快捷标签也能切界面
        await page.click('#nav a[data-view="home"]')
        await page.wait_for_timeout(400)
        await page.click(".quick-tabs span:nth-child(1)")
        await page.wait_for_timeout(600)
        check("首页「我要诊断」切到简历诊断",
              await page.evaluate("document.body.dataset.view") == "diagnose"
              and await page.eval_on_selector("#nav a.active", "el=>el.dataset.view") == "diagnose")
        await page.click('#nav a[data-view="home"]')
        await page.wait_for_timeout(300)
        await page.click(".quick-tabs span:nth-child(2)")
        await page.wait_for_timeout(600)
        check("首页「上海行情」切到行情",
              await page.evaluate("document.body.dataset.view") == "market")

        # 1.2 深链：新式 #/xxx 与旧式 #xxx 都能直达
        await page.goto(BASE + "/#/map", wait_until="networkidle")
        await page.wait_for_timeout(1400)
        hview = await page.evaluate("document.body.dataset.view")
        hshown = await page.evaluate("document.getElementById('mapSection').getClientRects().length>0")
        hact = await page.eval_on_selector("#nav a.active", "el=>el.dataset.view")
        check("深链 #/map 直达岗位地图", hview == "map" and hshown and hact == "map", f"{hview} {hact}")
        await page.goto(BASE + "/#marketSection", wait_until="networkidle")
        await page.wait_for_timeout(700)
        check("旧深链 #marketSection 兼容跳到行情",
              await page.evaluate("document.body.dataset.view") == "market")
        await page.goto(BASE + "/#/home", wait_until="networkidle")
        await page.wait_for_timeout(700)

        # 2. 岗位列表（先切到岗位界面）
        await page.click('#nav a[data-view="jobs"]')
        await page.wait_for_timeout(600)
        total = await page.inner_text("#jobTotal")
        # 从 API 拿真实总数，后续断言以此为基准
        meta = await page.evaluate("fetch('/api/jobs').then(r=>r.json())")
        EXPECTED_TOTAL = str(meta["total"])
        EXPECTED_DAZHUAN = str(meta["edu_count"].get("大专", 0))
        EXPECTED_BENKE = str(meta["edu_count"].get("本科", 0))
        NET_JOBS = sum(1 for j in meta["jobs"] if j.get("industry") == "网络工程")
        check("岗位默认总数与接口一致", total.strip() == EXPECTED_TOTAL, f"{total} / API={EXPECTED_TOTAL}")
        nz = await page.inner_text("#netZone")
        nz_ok = "大专" in nz and "本科" in nz
        check("网络岗专区统计", nz_ok, nz.split("\n")[0])
        await page.select_option("#jobIndustry", "网络工程")
        await page.wait_for_timeout(400)
        cards = await page.eval_on_selector_all(".job-card", "els=>els.length")
        edus = await page.eval_on_selector_all(".job-meta", "els=>els.map(e=>e.textContent)")
        check("网络岗筛选命中样本数",
              cards == NET_JOBS and all(("大专" in t or "本科" in t) for t in edus), f"{cards} 条")
        await page.select_option("#jobIndustry", "")
        await page.wait_for_timeout(300)
        await page.fill("#jobSearch", "运维")
        await page.wait_for_timeout(250)
        n_op = await page.inner_text("#jobTotal")
        check("搜索「运维」命中收敛", 10 <= int(n_op) < 30, f"{n_op} 条")
        await page.fill("#jobSearch", "")
        await page.select_option("#jobIndustry", "电商运营")
        await page.wait_for_timeout(250)
        n_ec = await page.inner_text("#jobTotal")
        ecom_api = str(sum(1 for j in meta["jobs"] if j.get("industry") == "电商运营"))
        check("按方向筛选「电商运营」", n_ec == ecom_api, f"{n_ec} 条")
        await page.select_option("#jobIndustry", "")
        await page.select_option("#jobSalary", "12-99")
        await page.wait_for_timeout(250)
        first_sal = await page.eval_on_selector(".job-card .job-salary", "el=>el.textContent")
        check("薪资 12k 以上筛选生效", "12" in first_sal or "17" in first_sal, first_sal)
        await page.select_option("#jobSalary", "")
        await page.select_option("#jobSort", "salary")
        await page.wait_for_timeout(250)
        salaries = await page.eval_on_selector_all(".job-card", "els=>els.map(e=>parseInt(e.querySelector('.job-salary').textContent.split('-')[1]))")
        check("薪资降序排序", salaries == sorted(salaries, reverse=True), str(salaries[:5]))
        await page.select_option("#jobSort", "default")

        # 3. 收藏 + 展开 + 带入 JD
        await page.click(".job-card .fav-btn")
        await page.wait_for_timeout(200)
        fav = await page.inner_text("#favTotal")
        check("收藏后计数 +1", fav.strip() == "1", fav)
        await page.reload(wait_until="networkidle")
        await page.wait_for_timeout(500)
        fav2 = await page.inner_text("#favTotal")
        check("收藏写入 localStorage 且刷新保留", fav2.strip() == "1", fav2)
        await page.click(".job-card .job-detail-btn")
        await page.wait_for_timeout(250)
        visible = await page.eval_on_selector(".job-detail", "el=>!el.classList.contains('hidden')")
        check("展开岗位职责", visible)
        await page.click(".job-card .job-jd-btn")
        await page.wait_for_timeout(700)
        jd = await page.input_value("#jd")
        role = await page.input_value("#role")
        check("一键带入 JD 到诊断表单", ("岗位职责" in jd and len(jd) > 60 and role), f"role={role}")
        jd_view = await page.evaluate("document.body.dataset.view")
        check("带入 JD 后跳到简历诊断界面", jd_view == "diagnose", jd_view)

        # 4. 深色模式
        light_bg = await page.eval_on_selector("body", "el=>getComputedStyle(el).backgroundColor")
        await page.click("#btnTheme")
        await page.wait_for_timeout(400)
        dark_bg = await page.eval_on_selector("body", "el=>getComputedStyle(el).backgroundColor")
        check("切换深色模式背景变化", light_bg != dark_bg, f"{light_bg} -> {dark_bg}")
        theme_attr = await page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("data-theme=dark", theme_attr == "dark")
        await page.reload(wait_until="networkidle")
        await page.wait_for_timeout(500)
        theme_after = await page.evaluate("document.documentElement.getAttribute('data-theme')")
        bg_after = await page.eval_on_selector("body", "el=>getComputedStyle(el).backgroundColor")
        check("深色模式刷新后保持", theme_after == "dark" and bg_after == dark_bg, f"{theme_after} {bg_after}")

        # 深色下截图
        await page.click('#nav a[data-nav="jobsSection"]')
        await page.wait_for_timeout(700)
        await page.screenshot(path=f"{OUT}/preview_7_深色岗位.png")

        # 5. 诊断流程（深色）
        await page.click('#nav a[data-view="diagnose"]')
        await page.wait_for_timeout(500)
        await page.click("#btnDemo")
        await page.wait_for_timeout(300)
        await page.click("#btnAnalyze")
        await page.wait_for_selector("#report .score-card", timeout=20000)
        await page.wait_for_timeout(900)
        score = await page.inner_text(".ring-score")
        check("诊断生成评分", score.split("/")[0].strip().isdigit(), score)
        async with page.expect_download(timeout=8000) as dl:
            await page.click("#btnDownload")
        got = await dl.value
        check("报告可导出 Markdown", got.suggested_filename.endswith(".md"), got.suggested_filename)
        nav_active = await page.eval_on_selector("#nav a.active", "el=>el.dataset.nav")
        check("生成报告后自动切到诊断报告界面",
              nav_active == "reportPanel" and await page.evaluate("document.body.dataset.view") == "report",
              nav_active)
        await page.screenshot(path=f"{OUT}/preview_8_深色诊断.png")

        # 5.5 岗位地图
        await page.click('#nav a[data-nav="mapSection"]')
        await page.wait_for_timeout(1200)
        canvas_box = await page.eval_on_selector("#jobMap canvas", "el=>el.width*el.height")
        check("地图画布已渲染", canvas_box > 100000, f"{canvas_box}px")
        chips = await page.eval_on_selector_all(".lg-chip", "els=>els.map(e=>e.dataset.ind)")
        check("图例按行业分组", len(chips) >= 5, json.dumps(chips, ensure_ascii=False))
        pin = await page.evaluate("""() => {
          const el=document.getElementById('jobMap');
          const ch=echarts.getInstanceByDom(el);
          const d=ch.getOption().series[1].data.find(x=>x.id==='j05');
          const px=ch.convertToPixel({geoIndex:0},d.value);
          const r=el.getBoundingClientRect();
          return {x:r.left+px[0], y:r.top+px[1]};}""")
        await page.mouse.click(pin["x"], pin["y"])
        await page.wait_for_timeout(500)
        detail_open = await page.eval_on_selector("#mapDetail", "el=>!el.classList.contains('hidden')")
        detail_text = await page.inner_text("#mapDetail")
        has_link = await page.eval_on_selector("#mapDetail a.go", "el=>el.href.includes('liepin.com')")
        check("点气泡弹出岗位详情并带猎聘链接", detail_open and "徐汇" in detail_text and has_link,
              detail_text.split("\n")[0])
        await page.click("#mapDetail .md-close")
        await page.wait_for_timeout(200)
        check("详情可关闭", await page.eval_on_selector("#mapDetail", "el=>el.classList.contains('hidden')"), "closed")
        before = await page.eval_on_selector("#jobMap", "el=>echarts.getInstanceByDom(el).getOption().series[1].data.length")
        await page.click('.lg-chip[data-ind="电商运营"]')
        await page.wait_for_timeout(400)
        after = await page.eval_on_selector("#jobMap", "el=>echarts.getInstanceByDom(el).getOption().series[1].data.length")
        ecom = sum(1 for j in meta["jobs"] if j.get("industry") == "电商运营")
        check("图例可筛选行业点位", after == before - ecom, f"{before} → {after}（电商 {ecom}）")
        await page.click('.lg-chip[data-ind="电商运营"]')
        await page.wait_for_timeout(300)
        await page.click('.rk-row[data-dist="徐汇区"]')
        await page.wait_for_timeout(500)
        xuhui = sum(1 for j in meta["jobs"] if j.get("district_key") == "徐汇区")
        only = await page.evaluate("""() => {
          const ch=echarts.getInstanceByDom(document.getElementById('jobMap'));
          const d=ch.getOption().series[1].data;
          return [d.length, d.every(x=>x.district.indexOf('徐汇')===0)];}""")
        check("区域排行可筛选点位", only[0] == xuhui and only[1], f"{only}")
        dist_open = await page.eval_on_selector("#mapDist", "el=>!el.classList.contains('hidden')")
        dist_text = await page.inner_text("#mapDist")
        n_items = await page.eval_on_selector_all("#mapDist .dist-jobs li", "els=>els.length")
        check("点区域弹出该区岗位列表", dist_open and n_items == xuhui and f"{xuhui} 个岗位" in dist_text,
              dist_text.split("\n")[0] + f" / {n_items} 条")
        has_ripple = await page.evaluate("""() => {
          const ch=echarts.getInstanceByDom(document.getElementById('jobMap'));
          return ch.getOption().series.some(s=>s.type==='effectScatter');}""")
        check("选中区域有涟漪动画点位", has_ripple, "effectScatter")
        await page.click("#mapDist .dist-jobs li")
        await page.wait_for_timeout(400)
        check("点区域列表项打开职位详情",
              not await page.eval_on_selector("#mapDetail", "el=>el.classList.contains('hidden')"),
              (await page.inner_text("#mapDetail")).split("\n")[0])
        await page.click("#mapDist .dist-clear")
        await page.wait_for_timeout(400)
        cleared = await page.evaluate("""() => {
          const ch=echarts.getInstanceByDom(document.getElementById('jobMap'));
          return [ch.getOption().series[1].data.length,
                  document.getElementById('mapDist').classList.contains('hidden')];}""")
        check("看全部恢复并收起列表", cleared[0] == int(EXPECTED_TOTAL) and cleared[1], f"{cleared}")

        # 5.6 街道视图（Leaflet + 高德路网）
        await page.click("#mapModes .mm-btn[data-mode='street']")
        await page.wait_for_timeout(3800)
        leaf = await page.locator("#streetMap.leaflet-container").count()
        tiles = await page.eval_on_selector_all("#streetMap img.leaflet-tile",
            "els=>els.filter(i=>i.complete&&i.naturalWidth>0).length")
        check("街道视图渲染路网底图", leaf == 1 and tiles >= 6, f"container={leaf} tiles={tiles}")
        dots = await page.locator("#streetMap .jm-dot").count()
        check("街道视图岗位气泡与总数一致", dots == int(EXPECTED_TOTAL), f"{dots} 个")
        await page.evaluate("streetState.jobsLayer.getLayers()[0].openPopup()")
        await page.wait_for_timeout(700)
        pop = await page.locator("#streetMap .jm-pop").count()
        pop_txt = await page.inner_text("#streetMap .jm-pop") if pop else ""
        check("街道视图气泡弹窗含薪资与区", pop >= 1 and ("k" in pop_txt and "区" in pop_txt),
              pop_txt.replace("\n", " ")[:40])
        zoom_before = await page.evaluate("streetState.map.getZoom()")
        await page.click('.rk-row[data-dist="浦东新区"]')
        await page.wait_for_timeout(2200)
        d_state = await page.evaluate("mapState.district")
        d_dots = await page.locator("#streetMap .jm-dot").count()
        zoom_after = await page.evaluate("streetState.map.getZoom()")
        ctr = await page.evaluate("()=>{const c=streetState.map.getCenter();return [c.lat,c.lng];}")
        ctr_ok = await page.evaluate("""(c)=>{const b=streetState.bounds['浦东新区'];
            return c[0]>b[0][0]&&c[0]<b[1][0]&&c[1]>b[0][1]&&c[1]<b[1][1];}""", ctr)
        check("街道视图按区下钻并聚焦该区", d_state == "浦东新区" and d_dots == 12 and ctr_ok and zoom_after >= 11.2,
              f"{d_state} {d_dots} 个 缩放 {zoom_before}→{zoom_after}")
        hl = await page.evaluate("""() => {
          let hit=0; streetState.distLayer.eachLayer(l=>{ if(l._distName==='浦东新区' && l.options.weight>2) hit++; });
          return hit;}""")
        check("选中区界加粗高亮", hl == 1, f"{hl}")
        tile_filter = await page.eval_on_selector("#streetMap .leaflet-tile-pane", "el=>getComputedStyle(el).filter")
        check("深色模式下底图反色滤镜生效", "invert" in tile_filter, tile_filter[:40])
        await page.screenshot(path=f"{OUT}/preview_45_街道视图深色.png")
        await page.click("#mapModes .mm-btn[data-mode='district']")
        await page.wait_for_timeout(900)
        back = await page.evaluate("""() => [document.getElementById('jobMap').classList.contains('hidden'),
            getComputedStyle(document.getElementById('streetMap')).display]""")
        check("可切回区县视图", back[0] is False and back[1] == "none", f"{back}")
        await page.click("#mapDist .dist-clear")
        await page.wait_for_timeout(400)

        # 6. 回浅色截图
        await page.click("#btnTheme")
        await page.wait_for_timeout(500)
        await page.click('#nav a[data-nav="jobsSection"]')
        await page.wait_for_timeout(800)
        await page.screenshot(path=f"{OUT}/preview_6_专科岗位.png")
        await page.click('#nav a[data-nav="marketSection"]')
        await page.wait_for_timeout(800)
        await page.screenshot(path=f"{OUT}/preview_9_上海行情.png")

        # 6.5 AI 求职对话
        await page.evaluate("window.scrollTo(0,0)")
        await page.wait_for_timeout(300)
        check("右下角有 AI 顾问入口", await page.is_visible("#chatFab"))
        await page.click("#chatFab")
        await page.wait_for_timeout(400)
        check("对话面板打开且有开场白", await page.is_visible("#chatPanel") and "上海校招求职顾问" in await page.inner_text("#chatLog"))
        await page.click('#chatQuick button[data-q="上海大专可投的网络岗有哪些？"]')
        await page.wait_for_timeout(2200)
        reply = await page.inner_text("#chatLog .msg:last-child")
        check("快捷提问返回上海大专网络岗", "网络" in reply and "大专" in reply and "k" in reply, reply[:40].replace("\n", " "))
        check("对话标注本地规则引擎", "本地规则" in await page.inner_text("#chatEngine"))
        await page.fill("#chatInput", "面试会问什么？")
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(1800)
        reply2 = await page.inner_text("#chatLog .msg:last-child")
        check("手动提问返回面试建议", "STAR" in reply2 or "面试" in reply2, reply2[:40].replace("\n", " "))
        check("对话轮次完整记录", await page.locator("#chatLog .msg").count() >= 5)
        await page.screenshot(path=f"{OUT}/preview_23_AI对话.png")
        await page.click("#chatClose")
        await page.wait_for_timeout(300)
        check("关闭面板恢复入口", await page.is_hidden("#chatPanel") and await page.is_visible("#chatFab"))

        # 6.6 学历筛选
        await page.click('#nav a[data-nav="jobsSection"]')
        await page.wait_for_timeout(400)
        await page.select_option("#jobEdu", "本科")
        await page.wait_for_timeout(400)
        cards = await page.locator("#jobGrid article").count()
        edus = await page.locator("#jobGrid .job-meta").all_inner_texts()
        check("学历筛选：本科", cards == int(EXPECTED_BENKE) and all("本科" in t for t in edus), f"{cards} 条")
        await page.select_option("#jobEdu", "大专")
        await page.wait_for_timeout(400)
        cards = await page.locator("#jobGrid article").count()
        edus = await page.locator("#jobGrid .job-meta").all_inner_texts()
        check("学历筛选：大专", cards == int(EXPECTED_DAZHUAN) and all("大专" in t for t in edus), f"{cards} 条")
        await page.select_option("#jobEdu", "")
        await page.wait_for_timeout(300)
        check("清空学历筛选回到总数", await page.inner_text("#jobTotal") == EXPECTED_TOTAL)

        # 7. 跨界面交互：首页入口 / 浏览器返回 / 岗位卡 / 报告空态
        await page.click('#nav a[data-view="home"]')
        await page.wait_for_timeout(450)
        check("首页 4 个快捷入口卡", await page.locator(".entry-card").count() == 4)
        await page.click('.entry-card[data-go="jobs"]')
        await page.wait_for_timeout(600)
        check("首页卡片跳到岗位库", await page.evaluate("document.body.dataset.view") == "jobs")
        await page.go_back()
        await page.wait_for_timeout(650)
        check("浏览器返回键回到首页", await page.evaluate("document.body.dataset.view") == "home")
        await page.click('.hh-chip[data-search="网络"]')
        await page.wait_for_timeout(600)
        v = await page.evaluate("document.body.dataset.view")
        kw = await page.input_value("#jobSearch")
        n_hit = await page.inner_text("#jobTotal")
        check("热门检索带关键词进岗位库", v == "jobs" and kw == "网络" and int(n_hit) > 0, f"{v} {kw} {n_hit} 条")
        await page.fill("#jobSearch", "")
        await page.wait_for_timeout(350)
        await page.click("#jobGrid .job-detail-btn")
        await page.wait_for_timeout(350)
        await page.click("#jobGrid .job-detail:not(.hidden) .job-map-btn")
        await page.wait_for_timeout(1200)
        v_map = await page.evaluate("document.body.dataset.view")
        d_open = await page.eval_on_selector("#mapDetail", "el=>!el.classList.contains('hidden')")
        check("岗位卡「在地图上查看位置」跳地图并弹详情", v_map == "map" and d_open, f"{v_map} detail={d_open}")

        await page.goto(BASE + "/#/report", wait_until="networkidle")
        await page.reload(wait_until="networkidle")
        await page.wait_for_timeout(700)
        empty_shown = await page.eval_on_selector("#emptyState", "el=>!el.classList.contains('hidden')")
        await page.click('.empty-actions [data-go="diagnose"]')
        await page.wait_for_timeout(550)
        check("报告空态「去填写简历」跳诊断界面",
              empty_shown and await page.evaluate("document.body.dataset.view") == "diagnose")

        await page.click('#nav a[data-view="home"]')
        await page.wait_for_timeout(450)
        await page.click("#btnDemoRun")
        await page.wait_for_selector("#report .score-card", timeout=25000)
        await page.wait_for_timeout(700)
        check("首页「载入示例·立即诊断」直达报告界面",
              await page.evaluate("document.body.dataset.view") == "report")

        check("控制台无报错", len(errors) == 0, " | ".join(errors[:3]))

        # 8. 移动端 390px：逐个界面检查横向溢出
        await page.set_viewport_size({"width": 390, "height": 844})
        for view, label in [("home", "首页"), ("diagnose", "简历诊断"), ("jobs", "上海岗位"),
                            ("map", "岗位地图"), ("market", "上海行情")]:
            await page.click(f'#nav a[data-view="{view}"]')
            await page.wait_for_timeout(550)
            overflow = await page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            check(f"移动端「{label}」无横向溢出", overflow <= 1, f"overflow={overflow}px")
        await page.click('#nav a[data-view="home"]')
        await page.wait_for_timeout(500)
        await page.screenshot(path=f"{OUT}/preview_10_移动端.png")
        await browser.close()

    bad = [r for r in results if not r[1]]
    print(f"\n合计 {len(results)} 项，通过 {len(results)-len(bad)}，失败 {len(bad)}")
    sys.exit(1 if bad else 0)

asyncio.run(main())
