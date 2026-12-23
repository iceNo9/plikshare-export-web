# PlikShare Export Web

轻量级 PlikShare 批量 ZIP 导出网页：粘贴文件 ID 或文件访问链接，服务端通过 Agent MCP 调用 `get_bulk_download_link`，下载 ZIP 并提供浏览器下载。

## 首次部署

1. 复制 `.env.example` 为 `.env`。
2. 在 `.env` 中填写 PlikShare Agent Token（不要提交到 Git）。
3. 确认 Agent 已获准访问目标文件，并启用了 `get_bulk_download_link`。
4. 执行 `docker compose up -d --build`。
5. 访问 `http://服务器IP:8080`。

## MCP 参数发现

服务端会在连接时调用 MCP `tools/list`，读取 `get_bulk_download_link` 的 Input Schema，并自动寻找字符串数组参数。如果存在多个候选参数，或还有其他必填参数，会报出明确错误。可按 PlikShare Agent 实际 Input Schema，在 `.env` 设置 `MCP_BULK_IDS_PARAM=真实属性名`。若工具要求其他必填参数，需要按实际 Schema 扩展 `app/mcp_client.py`，不会猜参数名。

## 默认配置

- MCP：`https://plikshare.serverhupo.pp.ua/mcp`
- Agent Token：仅从 `.env` 读取
- 容器端口：8080
- 单实例任务队列：同时执行 1 个任务
- 单次最多 500 个 ID
- ZIP 默认保留 24 小时
- 暂只解析 `fi_...` 文件 ID 和含 `fileId` 参数的 PlikShare HTTPS 访问链接；不解析文件夹 ID

## 反向代理与安全

NPM 上游指向 Docker 主机 IP:8080，域名建议 `export.serverhupo.pp.ua`。应用没有独立登录系统，建议在 Cloudflare Access 限制允许访问的邮箱，不要直接公开暴露。

## 当前版本限制

任务状态保存在进程内存，容器重启后任务记录会丢失；ZIP 文件保存在 `data/`，在任务过期清理时删除。后续可根据实际使用量增加 SQLite 持久化。

## 本地测试

`python -m unittest discover -s tests -v`
