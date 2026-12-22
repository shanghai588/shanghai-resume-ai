# -*- coding: utf-8 -*-
"""简历解析单测：PDF / DOCX / TXT / 异常分支"""
import io
import unittest

from docx import Document
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

from core import parser


def make_pdf(text: str = "上海大学 信息管理与信息系统 本科\n实习：数据分析") -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setFont("STSong-Light", 12)
    y = 800
    for line in text.split("\n"):
        c.drawString(60, y, line)
        y -= 20
    c.save()
    return buf.getvalue()


def make_docx(text: str = "上海大学 计算机 专科\n技能：SQL、Linux") -> bytes:
    doc = Document()
    for line in text.split("\n"):
        doc.add_paragraph(line)
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "证书"
    table.rows[0].cells[1].text = "HCIA"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class ParserTest(unittest.TestCase):
    def test_pdf(self):
        out = parser.parse("简历.pdf", make_pdf())
        self.assertTrue(out["ok"])
        self.assertIn("上海大学", out["text"])
        self.assertEqual(out["pages"], 1)
        self.assertGreater(out["chars"], 10)

    def test_docx_with_table(self):
        out = parser.parse("简历.docx", make_docx())
        self.assertIn("SQL", out["text"])
        self.assertIn("HCIA", out["text"])          # 表格内容也要读到
        self.assertEqual(out["format"], "Word")

    def test_txt_gbk(self):
        raw = "姓名：张三\n学历：大专\n技能：网络排障".encode("gb18030")
        out = parser.parse("a.txt", raw)
        self.assertIn("张三", out["text"])
        self.assertEqual(out["hints"]["degree"], "专科")

    def test_markdown(self):
        out = parser.parse("a.md", "# 简历\n\n- Python".encode("utf-8"))
        self.assertIn("Python", out["text"])

    def test_legacy_doc_rejected(self):
        with self.assertRaises(parser.ParseError) as ctx:
            parser.parse("old.doc", b"\xd0\xcf\x11\xe0")
        self.assertIn("docx", str(ctx.exception))

    def test_unsupported_ext(self):
        with self.assertRaises(parser.ParseError):
            parser.parse("a.png", b"123")

    def test_too_large(self):
        with self.assertRaises(parser.ParseError) as ctx:
            parser.parse("big.pdf", b"0" * (11 * 1024 * 1024))
        self.assertIn("10MB", str(ctx.exception))

    def test_empty(self):
        with self.assertRaises(parser.ParseError):
            parser.parse("empty.txt", b"")

    def test_broken_pdf(self):
        with self.assertRaises(parser.ParseError):
            parser.parse("bad.pdf", b"not a pdf at all")


if __name__ == "__main__":
    unittest.main()
