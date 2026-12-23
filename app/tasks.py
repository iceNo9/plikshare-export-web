import logging, threading, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import requests
from .mcp_client import PlikShareMCP, extract_download_info

log = logging.getLogger('plikshare_export')
lock = threading.Lock()
tasks = {}
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='export')

def now(): return datetime.now(timezone.utc)
def add_log(tid, message):
    with lock:
        if tid in tasks: tasks[tid]['logs'].append({'time':now().astimezone().strftime('%H:%M:%S'),'message':str(message)})
def set_task(tid, status, **kwargs):
    with lock:
        if tid in tasks: tasks[tid].update(status=status, updated_at=now(), **kwargs)
def cleanup(settings):
    cutoff=now()-timedelta(hours=settings.retention_hours)
    with lock:
        for tid in [k for k,v in tasks.items() if v['created_at'] < cutoff]:
            item=tasks.pop(tid)
            if item.get('file_path'):
                try: Path(item['file_path']).unlink(missing_ok=True)
                except OSError: log.exception('删除过期 ZIP 失败')

def create_task(ids, workspace_id, settings):
    cleanup(settings); tid=uuid.uuid4().hex
    with lock:
        tasks[tid]={'id':tid,'status':'queued','created_at':now(),'updated_at':now(),'total':len(ids),'workspace_id':workspace_id,'filename':None,'file_path':None,'error':None,'logs':[]}
    executor.submit(run_export,tid,ids,workspace_id,settings)
    return tid

def download_zip(url, target):
    last=None
    for attempt in range(3):
        try:
            with requests.get(url,stream=True,timeout=(20,300)) as r:
                r.raise_for_status()
                if 'text/html' in r.headers.get('Content-Type','').lower(): raise RuntimeError('下载链接返回 HTML，不是 ZIP')
                with target.open('wb') as f:
                    for chunk in r.iter_content(1024*1024):
                        if chunk: f.write(chunk)
            if target.stat().st_size == 0: raise RuntimeError('下载到的 ZIP 文件为空')
            return
        except Exception as e:
            last=e; target.unlink(missing_ok=True)
            if attempt == 2: break
    raise RuntimeError(f'ZIP 下载失败：{last}')

def run_export(tid, ids, workspace_id, settings):
    part=None
    try:
        set_task(tid,'connecting'); add_log(tid,f'准备打包 {len(ids)} 个文件'); add_log(tid,'正在连接 PlikShare MCP')
        client=PlikShareMCP(settings); tools=client.connect()
        if 'get_bulk_download_link' not in tools: raise RuntimeError('Agent 未开放 get_bulk_download_link，请在 Workspace Tools 中启用')
        add_log(tid,'MCP 连接成功，已发现批量下载工具')
        set_task(tid,'packing'); result=client.bulk_download(ids, workspace_id)
        info=extract_download_info(result)
        if not info.get('url'):
            detail=client.text(result.get('content',[]))
            raise RuntimeError('工具返回内容中没有识别到下载 URL：'+(detail[:1000] or str(result)[:1000]))
        add_log(tid,'已取得 ZIP 下载链接'); set_task(tid,'downloading')
        stamp=now().astimezone().strftime('%Y%m%d_%H%M%S')
        filename=Path(info.get('filename') or f'plikshare_export_{stamp}.zip').name
        if not filename.lower().endswith('.zip'): filename += '.zip'
        part=settings.data_dir/f'{tid}.zip.part'; final=settings.data_dir/f'{tid}.zip'
        download_zip(info['url'],part); part.replace(final)
        set_task(tid,'completed',filename=filename,file_path=str(final))
        add_log(tid,f'完成：ZIP 已下载，大小 {final.stat().st_size:,} 字节')
    except Exception as e:
        if part: part.unlink(missing_ok=True)
        log.exception('导出任务失败：%s',tid)
        set_task(tid,'failed',error=str(e)); add_log(tid,f'失败：{e}')

def get_task(tid):
    with lock:
        x=tasks.get(tid)
        if not x: return None
        return {'id':x['id'],'status':x['status'],'created_at':x['created_at'].isoformat(),'updated_at':x['updated_at'].isoformat(),'total':x['total'],'filename':x['filename'],'error':x['error'],'logs':list(x['logs']),'download_ready':x['status']=='completed' and bool(x['file_path'])}
def get_download(tid):
    with lock:
        x=tasks.get(tid)
        if not x or x['status']!='completed' or not x.get('file_path'): return None,None
        p=Path(x['file_path'])
        return (p,x['filename']) if p.is_file() else (None,None)
