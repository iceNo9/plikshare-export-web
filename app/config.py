import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    mcp_url: str
    token: str
    base_url: str
    workspace_external_id: str | None
    retention_hours: int
    max_ids: int
    timeout: int
    max_download_size_mb: int
    max_concurrent_downloads: int
    download_chunk_size: int
    cleanup_interval_seconds: int


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} 必须是正整数") from exc
    if value <= 0:
        raise RuntimeError(f"{name} 必须大于 0")
    return value


def load_settings():
    load_dotenv(".env")

    mcp_url = os.getenv("PLIKSHARE_MCP_URL", "").strip()
    token = os.getenv("PLIKSHARE_AGENT_TOKEN", "").strip()
    base_url = os.getenv("PLIKSHARE_BASE_URL", "").strip().rstrip("/")
    workspace_external_id = os.getenv("PLIKSHARE_WORKSPACE_EXTERNAL_ID", "").strip() or None

    if not mcp_url or not token or "在这里填写" in token or not base_url:
        raise RuntimeError(
            "请在 .env 中配置 PLIKSHARE_MCP_URL、PLIKSHARE_BASE_URL 和有效的 PLIKSHARE_AGENT_TOKEN"
        )

    parsed = urlsplit(base_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RuntimeError("PLIKSHARE_BASE_URL 必须是 HTTPS 地址")

    return Settings(
        mcp_url=mcp_url,
        token=token,
        base_url=base_url,
        workspace_external_id=workspace_external_id,
        retention_hours=_positive_int("TASK_RETENTION_HOURS", 24),
        max_ids=_positive_int("MAX_FILE_IDS", 500),
        timeout=_positive_int("MCP_TIMEOUT_SECONDS", 90),
        # 仅由环境变量控制，不设置代码层面的最大值。
        max_download_size_mb=_positive_int("MAX_DOWNLOAD_SIZE_MB", 1024),
        max_concurrent_downloads=_positive_int("MAX_CONCURRENT_DOWNLOADS", 2),
        download_chunk_size=_positive_int("DOWNLOAD_CHUNK_SIZE_KB", 1024) * 1024,
        cleanup_interval_seconds=_positive_int("CLEANUP_INTERVAL_MINUTES", 30) * 60,
    )
