# -*- coding: utf-8 -*-
"""引擎单元测试：python -m unittest discover -s tests -v"""
import unittest

from core import analyzer


WEAK_RESUME = """教育背景
上海大学 信息管理 本科

实习经历
2025.06-2025.09 某电商公司 运营实习生
· 参与用户增长项目，协助整理数据
· 负责周报制作，配合团队复盘

技能证书
Excel、CET-4
"""

STRONG_RESUME = """教育背景
上海大学  信息管理与信息系统  本科  2022.09-2026.06

实习经历
2025.06-2025.09  某电商科技有限公司  数据分析实习生
· 独立负责用户增长日报体系，使用 SQL + Python 清洗 120 万行订单数据，将取数耗时从 4 小时压缩至 20 分钟
· 搭建新用户漏斗看板（5 个环节），定位注册页流失问题，推动改版后转化率从 31% 提升至 38%
· 主导 3 组 A/B 测试，其中 2 组策略全量上线，带动月 GMV 增长 86 万元

项目经历
2024.09-2025.01  校园二手交易平台  数据负责人
· 设计埋点方案覆盖 12 个关键事件，用 Python 完成 3000 条用户行为分析，输出报告被社团采纳

技能证书
SQL、Python（Pandas）、Tableau、Excel、CET-6

荣誉奖项
校级一等奖学金（前 5%）
"""

JD = """任职要求：
1. 熟练使用 SQL、Python，熟悉 Tableau 等可视化工具；
2. 有 A/B 测试经验，能独立完成指标体系搭建；
3. 逻辑清晰，抗压能力强。
"""


def run(resume, jd=JD, role="数据分析", industry="电商/运营"):
    return analyzer.analyze({
        "school": "上海大学", "major": "信息管理与信息系统", "degree": "本科",
        "target_role": role, "target_industry": industry, "jd": jd, "resume": resume,
    })


class TestAnalyzer(unittest.TestCase):
    def test_report_shape(self):
        r = run(STRONG_RESUME)
        self.assertEqual(len(r["dimensions"]), 6)
        self.assertTrue(0 <= r["score"] <= 100)
        self.assertEqual(len(r["questions"]), 3)
        self.assertTrue(r["rewrites"])
        self.assertEqual(len(r["diagnosis"]["fatal"]), 3)
        self.assertIn("匹配度总评", r["markdown"])

    def test_quantified_beats_weak(self):
        weak, strong = run(WEAK_RESUME), run(STRONG_RESUME)
        self.assertGreater(strong["score"], weak["score"] + 15,
                           f"强简历 {strong['score']} 应显著高于弱简历 {weak['score']}")
        self.assertGreater(strong["signals"]["quant_ratio"], weak["signals"]["quant_ratio"])

    def test_keyword_coverage(self):
        r = run(STRONG_RESUME)
        self.assertIn("SQL", r["coverage"]["must_hit"])
        self.assertGreaterEqual(r["coverage"]["must_rate"], 60)

    def test_gap_detected_when_missing(self):
        r = run(WEAK_RESUME, jd="要求：精通 Verilog、FPGA，熟悉数字电路与版图设计。", role="硬件/芯片", industry="半导体/集成电路")
        self.assertLess(r["coverage"]["must_rate"], 40)
        self.assertTrue(any("缺失" in f["title"] for f in r["diagnosis"]["fatal"]))

    def test_quant_rewrite_marks_estimate(self):
        r = run(WEAK_RESUME)
        self.assertTrue(r["rewrites"][0]["is_estimate"])
        self.assertIn("量化", r["rewrites"][0]["after"])

    def test_empty_resume_has_low_score(self):
        r = run("")
        self.assertLess(r["score"], 60)

    def test_markdown_sections(self):
        md = run(STRONG_RESUME)["markdown"]
        for kw in ("简历诊断", "经历重塑", "面试预测", "行动清单"):
            self.assertIn(kw, md)

    def test_time_backwards_detected(self):
        r = run("""教育背景
上海大学 本科 2026.09-2022.06

实习经历
某公司 数据分析 2024.03-2024.01
""")
        self.assertTrue(r["signals"]["time_issues"], "应检测到时间倒挂")
        joined = "；".join(r["diagnosis"]["other_issues"])
        self.assertIn("时间倒挂", joined)

    def test_phone_detected(self):
        r = run("电话 13812345678\n" + STRONG_RESUME)
        self.assertTrue(r["signals"]["phone"])

    def test_free_email_warned_when_no_phone(self):
        r = run("联系: someone@163.com\n" + WEAK_RESUME)
        self.assertTrue(r["signals"]["email"])
        self.assertFalse(r["signals"]["phone"])
        joined = "；".join(r["diagnosis"]["other_issues"])
        self.assertIn("免费邮箱", joined)

    def test_top_school_detected(self):
        r = run(STRONG_RESUME)
        self.assertEqual(r["signals"]["school_top"], "上海大学")

    def test_shanghai_vocational_detected(self):
        r = run("""教育背景
上海电子信息职业技术学院 大专

实习经历
在机房值守，协助整理值班表
""")
        self.assertTrue(r["signals"]["school_local"])


if __name__ == "__main__":
    unittest.main()
