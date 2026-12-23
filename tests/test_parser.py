import unittest

from app.parser import extract_file_urls


BASE = "https://plikshare.serverhupo.pp.ua"
WORKSPACE = "w_1p8jbYxOw3YFV2ESNBhJm5"


class ParserTests(unittest.TestCase):
    def test_extract_and_deduplicate_urls(self):
        raw = f"""
| [https://plikshare.serverhupo.pp.ua/workspaces/{WORKSPACE}/explorer/fo_folder?fileId=fi_abc](https://plikshare.serverhupo.pp.ua/workspaces/{WORKSPACE}/explorer/fo_folder?fileId=fi_abc) |
| https://plikshare.serverhupo.pp.ua/workspaces/{WORKSPACE}/explorer/fo_folder?fileId=fi_def |
| https://plikshare.serverhupo.pp.ua/workspaces/{WORKSPACE}/explorer/fo_folder?fileId=fi_abc |
"""
        result = extract_file_urls(raw, BASE, WORKSPACE)
        self.assertEqual(result["workspace_id"], WORKSPACE)
        self.assertEqual(result["file_ids"], ["fi_abc", "fi_def"])
        self.assertEqual(result["duplicate_count"], 2)

    def test_reject_plain_file_id(self):
        with self.assertRaisesRegex(ValueError, "不支持直接输入文件 ID"):
            extract_file_urls("fi_abc", BASE)

    def test_reject_wrong_host(self):
        raw = f"https://evil.example/workspaces/{WORKSPACE}/explorer/fo_x?fileId=fi_abc"
        with self.assertRaisesRegex(ValueError, "域名"):
            extract_file_urls(raw, BASE)

    def test_reject_http(self):
        raw = f"http://plikshare.serverhupo.pp.ua/workspaces/{WORKSPACE}/explorer/fo_x?fileId=fi_abc"
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            extract_file_urls(raw, BASE)

    def test_reject_mixed_workspaces(self):
        raw = (
            f"{BASE}/workspaces/{WORKSPACE}/explorer/fo_x?fileId=fi_abc\n"
            f"{BASE}/workspaces/w_other/explorer/fo_x?fileId=fi_def"
        )
        with self.assertRaisesRegex(ValueError, "工作空间"):
            extract_file_urls(raw, BASE)

    def test_reject_configured_workspace_mismatch(self):
        raw = f"{BASE}/workspaces/w_other/explorer/fo_x?fileId=fi_abc"
        with self.assertRaisesRegex(ValueError, "不一致"):
            extract_file_urls(raw, BASE, WORKSPACE)


if __name__ == "__main__":
    unittest.main()
