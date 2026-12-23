import json, re, threading
from urllib.parse import urlparse
import requests

class PlikShareMCP:
    def __init__(self, settings):
        self.s = settings
        self.http = requests.Session()
        self.http.headers.update({'Authorization': f'Bearer {settings.token}', 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
        self.sid, self.rid, self.tools, self.protocol_version = None, 0, {}, None
        self.lock = threading.Lock()

    def rpc(self, method, params=None, notification=False):
        with self.lock:
            self.rid += 1
            body = {'jsonrpc': '2.0', 'method': method}
            if not notification: body['id'] = self.rid
            if params is not None: body['params'] = params
            headers = {'MCP-Session-Id': self.sid} if self.sid else {}
            if getattr(self, 'protocol_version', None): headers['MCP-Protocol-Version'] = self.protocol_version
            r = self.http.post(self.s.mcp_url, json=body, headers=headers, timeout=self.s.timeout)
            r.raise_for_status()
            self.sid = r.headers.get('Mcp-Session-Id') or r.headers.get('MCP-Session-Id') or self.sid
            if notification: return None
            if 'text/event-stream' in r.headers.get('Content-Type', '').lower():
                for line in r.iter_lines(decode_unicode=True):
                    if line and line.startswith('data:'):
                        item = json.loads(line[5:].strip())
                        if item.get('id') == body['id']: return item
                raise RuntimeError(f'MCP 没有返回 {method} 的有效响应')
            if not r.content: raise RuntimeError(f'MCP 对 {method} 返回空响应')
            return r.json()

    @staticmethod
    def check(result):
        if result.get('error'): raise RuntimeError(f"MCP 错误：{result['error']}")

    def connect(self):
        r = self.rpc('initialize', {'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'PlikShareExportWeb','version':'0.1.0'}})
        self.check(r)
        self.protocol_version = r.get('result', {}).get('protocolVersion')
        self.rpc('notifications/initialized', notification=True)
        r = self.rpc('tools/list', {})
        self.check(r)
        self.tools = {x['name']:x for x in r.get('result',{}).get('tools',[]) if x.get('name')}
        return self.tools

    def call(self, name, args):
        if name not in self.tools: raise RuntimeError(f'Agent 未开放工具：{name}')
        r = self.rpc('tools/call', {'name':name,'arguments':args})
        self.check(r)
        data = r.get('result',{})
        if data.get('isError'): raise RuntimeError(self.text(data.get('content',[])))
        return data

    @staticmethod
    def text(content):
        return '\n'.join(x.get('text','') for x in (content or []) if isinstance(x,dict))

    def bulk_args(self, ids):
        tool = self.tools.get('get_bulk_download_link')
        if not tool: raise RuntimeError('Agent 未开放 get_bulk_download_link，请在 Workspace Tools 中启用')
        schema = tool.get('inputSchema') or {}
        props, required = schema.get('properties') or {}, schema.get('required') or []
        override = self.s.bulk_ids_param
        if override:
            if override not in props: raise RuntimeError(f'MCP_BULK_IDS_PARAM={override} 不在工具参数中：{list(props)}')
            key = override
        else:
            candidates = [k for k,v in props.items() if isinstance(v,dict) and v.get('type')=='array' and (v.get('items') or {}).get('type')=='string']
            if len(candidates) == 1: key = candidates[0]
            elif len(candidates) > 1:
                preferred = [k for k in candidates if any(t in k.lower() for t in ('file','item','external','id'))]
                if len(preferred) == 1: key = preferred[0]
                else: raise RuntimeError('无法唯一判断批量 ID 参数候选：'+', '.join(candidates)+'；请设置 MCP_BULK_IDS_PARAM')
            else: raise RuntimeError('工具 Input Schema 中未发现字符串数组参数，请查看 PlikShare Agent 工具定义，并设置 MCP_BULK_IDS_PARAM')
        args = {key: ids}
        missing = [k for k in required if k not in args]
        if missing: raise RuntimeError('工具还有其他必填参数：'+', '.join(missing)+'；需按 Input Schema 配置')
        return args

    def bulk_download(self, ids):
        return self.call('get_bulk_download_link', self.bulk_args(ids))

def extract_download_info(data):
    fields=[]
    def walk(x, key=''):
        if isinstance(x,dict):
            for k,v in x.items(): walk(v,str(k).lower())
        elif isinstance(x,list):
            for v in x: walk(v,key)
        elif isinstance(x,str): fields.append((key,x))
    walk(data)
    url_keys={'url','download_url','downloadurl','download_link','downloadlink','archive_url','archiveurl'}
    name_keys={'name','filename','file_name','archive_name'}
    url=next((v for k,v in fields if k in url_keys and v.startswith(('http://','https://'))),None)
    name=next((v.strip() for k,v in fields if k in name_keys and v.strip()),None)
    if not url:
        for _,v in fields:
            m=re.findall(r'https?://[^\s"<>]+',v)
            if m: url=m[0].rstrip('.,)'); break
    if not url:
        for _,v in fields:
            try: nested=extract_download_info(json.loads(v))
            except (ValueError,TypeError): continue
            if nested.get('url'): return nested
    if url and urlparse(url).scheme not in ('http','https'): url=None
    return {'url':url,'filename':name}
