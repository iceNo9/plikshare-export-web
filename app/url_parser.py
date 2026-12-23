import re
from urllib.parse import urlparse, parse_qs, unquote


PLIKSHARE_HOST = "plikshare.serverhupo.pp.ua"


def parse_file_urls(raw_text: str, max_file_ids: int = 500):
    if not raw_text or not raw_text.strip():
        raise ValueError("请粘贴至少一个 PlikShare 文件链接")

    # 提取文本中的 HTTP/HTTPS URL，兼容 Markdown 和表格
    urls = re.findall(r'https?://[^\s<>"\']+', raw_text)

    if not urls:
        raise ValueError("没有识别到有效的 URL")

    file_ids = []
    workspace_ids = set()

    for raw_url in urls:
        url = raw_url.strip().rstrip("),，。；;|")
        parsed = urlparse(url)

        if parsed.scheme != "https":
            raise ValueError(f"只允许 HTTPS 链接：{url}")

        if parsed.hostname != PLIKSHARE_HOST:
            raise ValueError(f"不是本 PlikShare 实例的链接：{url}")

        match = re.fullmatch(
            r"/workspaces/([^/]+)/explorer/([^/]+)/?",
            unquote(parsed.path)
        )

        if not match:
            raise ValueError(f"无法识别 PlikShare 文件链接：{url}")

        workspace_id = match.group(1)

        query = parse_qs(parsed.query)
        file_id = query.get("fileId", [None])[0]

        if not file_id or not file_id.startswith("fi_"):
            raise ValueError(f"链接中缺少有效的 fileId：{url}")

        workspace_ids.add(workspace_id)
        file_ids.append(file_id)

    if len(workspace_ids) != 1:
        raise ValueError("一次导出只能包含同一个工作空间的文件")

    # 去重，保持原有顺序
    file_ids = list(dict.fromkeys(file_ids))

    if len(file_ids) > max_file_ids:
        raise ValueError(f"文件数量超过限制，最多允许 {max_file_ids} 个")

    return {
        "workspace_id": workspace_ids.pop(),
        "file_ids": file_ids,
        "total": len(file_ids),
    }