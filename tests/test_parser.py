import unittest
from app.parser import extract_file_ids
class ParserTests(unittest.TestCase):
    def test_deduplicate_order(self):
        r=extract_file_ids('fi_abc\nfi_def\nfi_abc\nbad','https://plikshare.example.com')
        self.assertEqual(r['file_ids'],['fi_abc','fi_def']); self.assertEqual(r['duplicate_count'],1); self.assertEqual(r['invalid_lines'],['bad'])
    def test_link_host_and_https(self):
        r=extract_file_ids('https://plikshare.example.com/f?fileId=fi_ok\nhttps://evil.test/f?fileId=fi_no\nhttp://plikshare.example.com/f?fileId=fi_http','https://plikshare.example.com')
        self.assertEqual(r['file_ids'],['fi_ok']); self.assertEqual(len(r['invalid_lines']),2)
if __name__=='__main__': unittest.main()
