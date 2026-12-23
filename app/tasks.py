import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from .mcp_client import PlikShareMCP, extract_download_info

log = logging.getLogger("plikshare_export")
lock = threading.Lock()
tasks = {}
active_downloads = 0
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="export")


def now():
    return datetime.now(timezone.utc)


def add_log(tid, message):
    with lock:
        if tid in tasks:
            tasks[tid]["logs"].append({
                "time": now().astimezone().strftime("%H:%M:%S"),
                "message": str(message),
            })


def set_task(tid, status, **kwargs):
    with lock:
        if tid in tasks:
            tasks[tid].update(status=status, updated_at=now(), **kwargs)


def cleanup(settings):
    cutoff = now() - timedelta(hours=settings.retention_hours)
    terminal = {"ready", "completed", "failed"}
    with lock:
        expired = [
            tid for tid, item in tasks.items()
            if item["status"] in terminal and item["created_at"] < cutoff
        ]
        for tid in expired:
            tasks.pop(tid, None)
    if expired:
        log.info("已清理 %s 条过期任务记录", len(expired))


def create_task(ids, workspace_id, settings):
    cleanup(settings)
    tid = uuid.uuid4().hex
    with lock:
        tasks[tid] = {
            "id": tid,
            "status": "queued",
            "created_at": now(),
            "updated_at": now(),
            "total": len(ids),
            "workspace_id": workspace_id,
            "filename": None,
            "download_url": None,
            "error": None,
            "logs": [],
        }
    executor.submit(run_export, tid, ids, workspace_id, settings)
    return tid


def run_export(tid, ids, workspace_id, settings):
    client = None
    try:
        set_task(tid, "connecting")
        add_log(tid, f"准备打包 {len(ids)} 个文件")
        add_log(tid, "正在连接 PlikShare MCP")
        client = PlikShareMCP(settings)
        tools = client.connect()
        if "get_bulk_download_link" not in tools:
            raise RuntimeError("Agent 未开放 get_bulk_download_link，请在 Workspace Tools 中启用")
        add_log(tid, "MCP 连接成功，已发现批量下载工具")

        set_task(tid, "packing")
        result = client.bulk_download(ids, workspace_id)
        info = extract_download_info(result)
        if not info.get("url"):
            detail = client.text(result.get("content", []))
            raise RuntimeError(
                "工具返回内容中没有识别到下载 URL：" + (detail[:1000] or str(result)[:1000])
            )

        stamp = now().astimezone().strftime("%Y%m%d_%H%M%S")
        filename = PurePosixPath(info.get("filename") or f"plikshare_export_{stamp}.zip").name
        if not filename.lower().endswith(".zip"):
            filename += ".zip"

        # 下载 URL 只保存在服务端进程内存，不发送给浏览器。
        set_task(tid, "ready", filename=filename, download_url=info["url"])
        add_log(tid, "PlikShare 已生成 ZIP 下载链接，等待浏览器连接")
        add_log(tid, "下载将采用流式转发，不在服务器保存完整 ZIP")
    except Exception as exc:
        log.exception("导出任务准备失败：%s", tid)
        set_task(tid, "failed", error=str(exc))
        add_log(tid, f"失败：{exc}")
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def reserve_download(tid, settings):
    global active_downloads
    with lock:
        item = tasks.get(tid)
        if not item:
            raise LookupError("任务不存在或已过期")
        if item["status"] != "ready" or not item.get("download_url"):
            raise RuntimeError("任务尚未准备好，或下载已经开始")
        if active_downloads >= settings.max_concurrent_downloads:
            raise OverflowError("当前下载任务已达到并发上限，请稍后重试")
        active_downloads += 1
        item.update(status="downloading", updated_at=now())
        return item["download_url"], item["filename"]


def finish_download(tid, success, error=None):
    global active_downloads
    with lock:
        active_downloads = max(0, active_downloads - 1)
        item = tasks.get(tid)
        if not item:
            return
        if success:
            item.update(status="completed", updated_at=now(), download_url=None, error=None)
        elif error:
            item.update(status="failed", updated_at=now(), error=str(error), download_url=None)
        else:
            # 浏览器主动中断时保留下载链接，允许重新发起下载。
            item.update(status="ready", updated_at=now())


def get_task(tid):
    with lock:
        item = tasks.get(tid)
        if not item:
            return None
        return {
            "id": item["id"],
            "status": item["status"],
            "created_at": item["created_at"].isoformat(),
            "updated_at": item["updated_at"].isoformat(),
            "total": item["total"],
            "filename": item["filename"],
            "error": item["error"],
            "logs": list(item["logs"]),
            "download_ready": item["status"] == "ready",
        }
