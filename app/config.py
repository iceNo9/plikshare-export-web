import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    mcp_url: str
    token: str
    base_url: str
    workspace_external_id: str | None
    data_dir: Path
    retention_hours: int
    max_ids: int
    timeout: int
    bulk_ids_param: str | None


def load_settings():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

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

    data_dir = Path(os.getenv("DATA_DIR", "/app/data")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        mcp_url=mcp_url,
        token=token,
        base_url=base_url,
        workspace_external_id=workspace_external_id,
        data_dir=data_dir,
        retention_hours=max(1, int(os.getenv("TASK_RETENTION_HOURS", "24"))),
        max_ids=max(1, int(os.getenv("MAX_FILE_IDS", "500"))),
        timeout=max(10, int(os.getenv("MCP_TIMEOUT_SECONDS", "90"))),
        bulk_ids_param=os.getenv("MCP_BULK_IDS_PARAM", "").strip() or None,
    )
