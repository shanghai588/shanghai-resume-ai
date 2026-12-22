# -*- coding: utf-8 -*-
"""AI 对话：本地兜底回答与流式分块"""
import unittest

from core import chat


class ChatLocalTest(unittest.TestCase):
    def test_job_question_hits_network_jobs(self):
        text = chat.local_reply("上海大专可投的网络岗有哪些？", {"degree": "大专"})
        self.assertIn("大专", text)
        self.assertIn("网络", text)
        self.assertGreaterEqual(text.count("- "), 3)

    def test_salary_question_uses_market_base(self):
        text = chat.local_reply("上海应届生工资多少")
        self.assertIn("12317", text)
        self.assertIn("12.47", text)

    def test_resume_question_uses_report_flaws(self):
        profile = {"report": {"score": 46, "percentile": {"label": "后 30%"}, "flaws": ["缺量化", "学生气"]}}
        text = chat.local_reply("我简历怎么改", profile)
        self.assertIn("46", text)
        self.assertIn("缺量化", text)

    def test_degree_question(self):
        self.assertIn("专升本", chat.local_reply("大专是不是没机会"))

    def test_empty_message_gives_hint(self):
        self.assertIn("想聊哪块", chat.local_reply("  "))

    def test_context_contains_profile_and_baseline(self):
        ctx = chat.build_context({
            "school": "上海第二工业大学", "major": "计算机网络技术", "degree": "大专",
            "role": "网络运维", "report": {"score": 61, "flaws": ["项目太薄"]},
        })
        self.assertIn("上海第二工业大学", ctx)
        self.assertIn("61", ctx)
        self.assertIn("12317", ctx)
        self.assertIn("项目太薄", ctx)

    def test_stream_chunks_rebuild_reply(self):
        profile = {"degree": "大专"}
        pieces = [p for p, eng in chat.stream_chat("上海大专网络岗", [], profile)]
        self.assertTrue(all(eng == "local" for _, eng in chat.stream_chat("x", [], profile)))
        self.assertEqual("".join(pieces), chat.local_reply("上海大专网络岗", profile))
        self.assertGreater(len(pieces), 3)


if __name__ == "__main__":
    unittest.main()
