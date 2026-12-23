import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import load_settings
from .parser import extract_file_urls
from .tasks import cleanup, create_task, finish_download, get_task, reserve_download

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
settings = load_settings()


@asynccontextmanager
async def lifespan(app):
    cleanup(settings)

    async def cleaner():
        while True:
            await asyncio.sleep(settings.cleanup_interval_seconds)
            cleanup(settings)

    worker = asyncio.create_task(cleaner())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="PlikShare Export Web", version="0.2.2", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


class ExportRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200000)


@app.get("/")
def index():
    return FileResponse("app/templates/index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "plikshare-export-web", "version": "0.2.2"}


@app.post("/api/exports")
def start(payload: ExportRequest):
    try:
        parsed = extract_file_urls(
            payload.text,
            settings.base_url,
            settings.workspace_external_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    ids = parsed["file_ids"]
    if not ids:
        raise HTTPException(400, "没有识别到有效文件链接")
    if len(ids) > settings.max_ids:
        raise HTTPException(400, f"单次最多 {settings.max_ids} 个，当前识别到 {len(ids)} 个")

    task_id = create_task(ids, parsed["workspace_id"], settings)
    return {
        "task_id": task_id,
        "total": len(ids),
        "duplicate_count": parsed["duplicate_count"],
        "workspace_id": parsed["workspace_id"],
    }


@app.get("/api/exports/{tid}")
def status(tid: str):
    cleanup(settings)
    result = get_task(tid)
    if not result:
        raise HTTPException(404, "任务不存在或已过期")
    return result


@app.get("/api/exports/{tid}/download")
def download(tid: str):
    try:
        download_url, filename = reserve_download(tid, settings)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(429, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc

    upstream = None
    try:
        upstream = requests.get(
            download_url,
            stream=True,
            allow_redirects=True,
            headers={"Accept-Encoding": "identity"},
            timeout=(20, 300),
        )
        upstream.raise_for_status()

        content_type = upstream.headers.get("Content-Type", "").lower()
        if "text/html" in content_type:
            raise RuntimeError("下载链接返回 HTML，不是 ZIP")

        max_bytes = settings.max_download_size_mb * 1024 * 1024
        content_length = upstream.headers.get("Content-Length")
        if content_length:
            try:
                declared_size = int(content_length)
            except ValueError:
                declared_size = None
            if declared_size is not None and declared_size > max_bytes:
                raise RuntimeError(
                    f"ZIP 超过大小限制：{declared_size:,} 字节，"
                    f"当前限制 {settings.max_download_size_mb} MB"
                )
        else:
            declared_size = None

    except Exception as exc:
        if upstream is not None:
            upstream.close()
        finish_download(tid, success=False, error=str(exc))
        logging.exception("打开上游 ZIP 下载流失败")
        status_code = 413 if "超过大小限制" in str(exc) else 502
        raise HTTPException(status_code, f"无法开始 ZIP 下载：{exc}") from exc

    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
    }
    if declared_size is not None:
        headers["Content-Length"] = str(declared_size)

    def stream():
        total = 0
        finished = False
        try:
            for chunk in upstream.iter_content(chunk_size=settings.download_chunk_size):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    message = (
                        f"ZIP 超过大小限制：已接收超过 {settings.max_download_size_mb} MB，"
                        "传输已中止"
                    )
                    finish_download(tid, success=False, error=message)
                    finished = True
                    raise RuntimeError(message)
                yield chunk

            if total == 0:
                raise RuntimeError("下载到的 ZIP 文件为空")
            finish_download(tid, success=True)
            finished = True
            logging.info("任务 %s 流式下载完成：%s 字节", tid, total)
        except GeneratorExit:
            if not finished:
                finish_download(tid, success=False)
            logging.info("任务 %s 的浏览器下载连接已中断", tid)
            raise
        except Exception as exc:
            if not finished:
                finish_download(tid, success=False, error=str(exc))
            logging.exception("任务 %s 流式转发失败", tid)
            raise
        finally:
            upstream.close()

    return StreamingResponse(stream(), media_type="application/zip", headers=headers)
