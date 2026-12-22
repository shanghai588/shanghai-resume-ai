# -*- coding: utf-8 -*-
"""大模型配置层单元测试：不联网，只验证读写、脱敏、兜底。"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from core import config


class LLMConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_path = config.CONFIG_PATH
        config.CONFIG_PATH = Path(self.tmp.name) / "config.json"
        for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"):
            os.environ.pop(k, None)

    def tearDown(self):
        config.CONFIG_PATH = self.old_path
        self.tmp.cleanup()

    def test_default_is_not_ready(self):
        self.assertFalse(config.active())
        self.assertFalse(config.public()["ready"])

    def test_save_and_mask(self):
        config.save({"provider": "deepseek", "base_url": "https://api.deepseek.com/v1",
                     "model": "deepseek-chat", "api_key": "sk-abcdefgh12345678", "enabled": True})
        pub = config.public()
        self.assertTrue(pub["ready"])
        self.assertNotIn("sk-abcdefgh12345678", json.dumps(pub, ensure_ascii=False))
        self.assertTrue(pub["api_key_masked"].startswith("sk-a"))
        self.assertEqual(pub["provider"], "deepseek")

    def test_empty_key_keeps_old(self):
        config.save({"provider": "custom", "base_url": "http://x/v1", "model": "m", "api_key": "sk-old-000000", "enabled": True})
        config.save({"provider": "custom", "base_url": "http://x/v1", "model": "m", "api_key": "", "enabled": True})
        self.assertEqual(config.load()["api_key"], "sk-old-000000")

    def test_disabled_is_not_active(self):
        config.save({"provider": "custom", "base_url": "http://x/v1", "model": "m", "api_key": "sk-1", "enabled": False})
        self.assertFalse(config.active())

    def test_env_fallback(self):
        os.environ.update({"LLM_BASE_URL": "http://env/v1", "LLM_MODEL": "env-model", "LLM_API_KEY": "sk-env"})
        try:
            cfg = config.load()
            self.assertEqual(cfg["model"], "env-model")
            self.assertTrue(config.active())
        finally:
            for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"):
                os.environ.pop(k, None)


if __name__ == "__main__":
    unittest.main()
