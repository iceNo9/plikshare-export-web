import re
from urllib.parse import parse_qs, unquote, urlsplit

FILE_ID_RE = re.compile(r"fi_[A-Za-z0-9_-]+")
URL_RE = re.compile(r"""https?://[^\s<>"'|)\]]+""", re.IGNORECASE)


def extract_file_urls(raw_text: str, base_url: str, allowed_workspace_id: str | None = None):
    """从粘贴文本中提取 PlikShare 文件链接；仅接受本实例 HTTPS 文件 URL。"""
    if not raw_text or not raw_text.strip():
        raise ValueError("请粘贴至少一个 PlikShare 文件链接")

    base = urlsplit(base_url)
    expected_host = (base.hostname or "").lower()
    if not expected_host:
        raise ValueError("服务端 PlikShare 地址配置无效")

    urls = URL_RE.findall(raw_text)
    if not urls:
        raise ValueError("没有识别到 PlikShare 文件链接；请粘贴包含 fileId 参数的文件访问 URL，不支持直接输入文件 ID")

    file_ids = []
    workspace_ids = set()
    seen = set()
    duplicate_count = 0

    for raw_url in urls:
        # Markdown 链接、表格及句末标点可能紧贴 URL
        url = raw_url.strip().rstrip("]),}，。；;.!?")
        try:
            parsed = urlsplit(url)
            if parsed.scheme.lower() != "https":
                raise ValueError("只允许 HTTPS 文件链接")
            if (parsed.hostname or "").lower() != expected_host:
                raise ValueError("链接域名不是当前配置的 PlikShare 实例")
            if parsed.port not in (None, 443) or parsed.username or parsed.password:
                raise ValueError("链接包含不允许的端口或用户信息")
            if parsed.fragment:
                raise ValueError("文件链接不应包含 URL fragment")

            match = re.fullmatch(
                r"/workspaces/([^/]+)/explorer/([^/]+)/?",
                unquote(parsed.path),
            )
            if not match:
                raise ValueError("不是受支持的 PlikShare 文件访问链接")

            workspace_id = match.group(1)
            query = parse_qs(parsed.query, keep_blank_values=True)
            values = query.get("fileId", [])
            if len(values) != 1 or not FILE_ID_RE.fullmatch(values[0]):
                raise ValueError("链接必须且只能包含一个有效的 fileId 参数")

            if allowed_workspace_id and workspace_id != allowed_workspace_id:
                raise ValueError("链接所属工作空间与服务端允许的工作空间不一致")

            workspace_ids.add(workspace_id)
            file_id = values[0]
            if file_id in seen:
                duplicate_count += 1
                continue
            seen.add(file_id)
            file_ids.append(file_id)
        except (ValueError, TypeError) as exc:
            # 保留具体原因，便于前端提示；不把原始 URL 回显到日志
            raise ValueError(f"无效的 PlikShare 链接：{exc}") from exc

    if len(workspace_ids) != 1:
        raise ValueError("一次导出只能包含同一个工作空间的文件")

    return {
        "workspace_id": next(iter(workspace_ids)),
        "file_ids": file_ids,
        "duplicate_count": duplicate_count,
        "total": len(file_ids),
    }


# 保留旧名称的兼容别名，避免其他模块导入时立即失效。
extract_file_ids = extract_file_urls
