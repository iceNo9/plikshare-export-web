import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .config import load_settings
from .parser import extract_file_urls
from .tasks import cleanup, create_task, get_download, get_task

logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(name)s %(message)s')
settings=load_settings()
@asynccontextmanager
async def lifespan(app):
    settings.data_dir.mkdir(parents=True,exist_ok=True); cleanup(settings)
    async def cleaner():
        while True:
            await asyncio.sleep(3600)
            cleanup(settings)
    worker=asyncio.create_task(cleaner())
    try: yield
    finally:
        worker.cancel()
app=FastAPI(title='PlikShare Export Web',version='0.2.1',lifespan=lifespan)
app.mount('/static',StaticFiles(directory='app/static'),name='static')
class ExportRequest(BaseModel): text: str=Field(min_length=1,max_length=200000)
@app.get('/')
def index(): return FileResponse('app/templates/index.html')
@app.get('/api/health')
def health(): return {'status':'ok','service':'plikshare-export-web'}
@app.post('/api/exports')
def start(payload: ExportRequest):
    try:
        parsed = extract_file_urls(
            payload.text,
            settings.base_url,
            settings.workspace_external_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    ids = parsed['file_ids']
    if not ids:
        raise HTTPException(400, '没有识别到有效文件链接')
    if len(ids) > settings.max_ids:
        raise HTTPException(400, f'单次最多 {settings.max_ids} 个，当前识别到 {len(ids)} 个')

    task_id = create_task(ids, parsed['workspace_id'], settings)
    return {
        'task_id': task_id,
        'total': len(ids),
        'duplicate_count': parsed['duplicate_count'],
        'workspace_id': parsed['workspace_id'],
    }


@app.get('/api/exports/{tid}')
def status(tid:str):
    cleanup(settings); result=get_task(tid)
    if not result: raise HTTPException(404,'任务不存在或已过期')
    return result
@app.get('/api/exports/{tid}/download')
def download(tid:str):
    path,name=get_download(tid)
    if not path: raise HTTPException(404,'ZIP 尚未准备好或已过期')
    return FileResponse(path,media_type='application/zip',filename=name)
