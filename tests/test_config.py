import os
import unittest
from unittest.mock import patch

from app.config import load_settings


class DownloadLimitConfigTests(unittest.TestCase):
    def test_size_limit_is_configurable_without_code_maximum(self):
        env = {
            "PLIKSHARE_MCP_URL": "https://example.invalid/mcp",
            "PLIKSHARE_BASE_URL": "https://plikshare.example.invalid",
            "PLIKSHARE_AGENT_TOKEN": "unit-test-token",
            "MAX_DOWNLOAD_SIZE_MB": "4096",
        }
        with patch.dict(os.environ, env, clear=False):
            settings = load_settings()
        self.assertEqual(settings.max_download_size_mb, 4096)

    def test_size_limit_must_be_positive(self):
        env = {
            "PLIKSHARE_MCP_URL": "https://example.invalid/mcp",
            "PLIKSHARE_BASE_URL": "https://plikshare.example.invalid",
            "PLIKSHARE_AGENT_TOKEN": "unit-test-token",
            "MAX_DOWNLOAD_SIZE_MB": "0",
        }
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaisesRegex(RuntimeError, "必须大于 0"):
                load_settings()


if __name__ == "__main__":
    unittest.main()
