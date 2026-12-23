import asyncio
import os
import uuid
import unittest
from unittest.mock import patch

os.environ.setdefault("PLIKSHARE_MCP_URL", "https://example.invalid/mcp")
os.environ.setdefault("PLIKSHARE_BASE_URL", "https://plikshare.example.invalid")
os.environ.setdefault("PLIKSHARE_AGENT_TOKEN", "unit-test-token")
os.environ["MAX_DOWNLOAD_SIZE_MB"] = "1"
os.environ["MAX_CONCURRENT_DOWNLOADS"] = "2"

from fastapi import HTTPException

from app import tasks as task_store
from app.main import download, settings


class FakeResponse:
    def __init__(self, chunks, content_length=None, content_type="application/zip"):
        self.chunks = chunks
        self.headers = {"Content-Type": content_type}
        if content_length is not None:
            self.headers["Content-Length"] = str(content_length)
        self.closed = False

    def raise_for_status(self):
        return None

    def iter_content(self, chunk_size):
        yield from self.chunks

    def close(self):
        self.closed = True


class StreamingDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tid = uuid.uuid4().hex
        with task_store.lock:
            task_store.tasks[self.tid] = {
                "id": self.tid,
                "status": "ready",
                "created_at": task_store.now(),
                "updated_at": task_store.now(),
                "total": 3,
                "workspace_id": "w_test",
                "filename": "test-export.zip",
                "download_url": "https://download.example.invalid/archive.zip",
                "error": None,
                "logs": [],
            }

    def tearDown(self):
        with task_store.lock:
            task_store.tasks.pop(self.tid, None)

    def consume(self, response):
        async def _consume():
            return [chunk async for chunk in response.body_iterator]
        return asyncio.run(_consume())

    def test_streams_chunks_and_marks_completed(self):
        payload = [b"zip-part-1", b"zip-part-2"]
        fake = FakeResponse(payload, content_length=sum(map(len, payload)))
        with patch("app.main.requests.get", return_value=fake):
            response = download(self.tid)
            chunks = self.consume(response)

        self.assertEqual(chunks, payload)
        self.assertTrue(fake.closed)
        self.assertEqual(task_store.get_task(self.tid)["status"], "completed")

    def test_aborts_when_actual_stream_exceeds_env_limit(self):
        fake = FakeResponse([b"a" * (600 * 1024), b"b" * (500 * 1024)])
        with patch("app.main.requests.get", return_value=fake):
            response = download(self.tid)
            with self.assertRaises(RuntimeError):
                self.consume(response)

        self.assertTrue(fake.closed)
        result = task_store.get_task(self.tid)
        self.assertEqual(result["status"], "failed")
        self.assertIn("超过大小限制", result["error"])

    def test_rejects_content_length_over_env_limit_before_stream(self):
        fake = FakeResponse([], content_length=2 * 1024 * 1024)
        with patch("app.main.requests.get", return_value=fake):
            with self.assertRaises(HTTPException) as caught:
                download(self.tid)

        self.assertEqual(caught.exception.status_code, 413)
        self.assertTrue(fake.closed)
        self.assertEqual(task_store.get_task(self.tid)["status"], "failed")


if __name__ == "__main__":
    unittest.main()
