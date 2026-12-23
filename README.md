# PlikShare Export Web

**当前版本：0.2.2**

轻量级 PlikShare 批量 ZIP 导出网页。用户粘贴 PlikShare 文件访问 URL（每行一个），后端提取工作空间 ID 和 `fileId`，通过 Agent MCP 调用 `get_bulk_download_link`，然后由服务端将 PlikShare ZIP 下载流实时转发给浏览器。

## 0.2.2 更新

- ZIP 下载改为 HTTP 流式转发：服务端不再先完整下载 ZIP 到本地。
- 不再创建 ZIP / `.part` 临时文件，不需要数据卷或临时磁盘空间。
- 下载按固定大小的数据块转发，内存占用与 ZIP 总大小无关。
- 增加下载大小限制，支持检查 `Content-Length` 并在传输过程中累计字节数。
- 增加并发下载限制、浏览器中断处理和上游连接释放。
- 所有下载参数均由 `.env` 控制，不设置代码层面的大小上限。

## 输入链接格式

支持如下 PlikShare 文件访问链接：

`https://plikshare.serverhupo.pp.ua/workspaces/{workspaceId}/explorer/{folderId}?fileId={fileId}`

- 只接受 HTTPS。
- 只接受 `PLIKSHARE_BASE_URL` 配置的主机名。
- 只接受 `/workspaces/{workspaceId}/explorer/{folderId}` 路径及一个有效的 `fileId=fi_...` 参数。
- 不接受直接输入 `fi_...` 文件 ID，也不接受文件夹链接。
- 一次导出只能包含同一个工作空间的文件。
- 自动去重并保留首次出现顺序。
- 支持从 Excel / Markdown 表格复制多条 URL。

## GitHub 自动构建与发布

工作流在推送默认分支时运行测试并构建多架构镜像（`linux/amd64`、`linux/arm64`），默认分支同时更新 `latest`。推送 `v*.*.*` 标签时发布版本号镜像并创建 GitHub Release，附带源码 ZIP。

发布 0.2.2：

```bash
git add .
git commit -m "Release v0.2.2"
git push origin main
git tag v0.2.2
git push origin v0.2.2
```

## 部署

复制 `.env.example` 为 `.env`，填写 `PLIKSHARE_AGENT_TOKEN`，确认 MCP URL 和 PlikShare 地址，然后：

```bash
docker compose pull
docker compose up -d
```

本地源码构建：

```bash
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

访问 `http://服务器IP:8080`。更新镜像同样执行 `docker compose pull` 和 `docker compose up -d`。

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---:|---|
| `MAX_DOWNLOAD_SIZE_MB` | `1024` | 单个 ZIP 最大大小，超过后中止 |
| `MAX_CONCURRENT_DOWNLOADS` | `2` | 同时进行的浏览器下载数 |
| `DOWNLOAD_CHUNK_SIZE_KB` | `1024` | 每次从上游读取的数据块大小 |
| `CLEANUP_INTERVAL_MINUTES` | `30` | 任务记录清理周期 |
| `TASK_RETENTION_HOURS` | `24` | 已完成/失败任务记录保留时间 |
| `MAX_FILE_IDS` | `500` | 单次最多文件 ID 数 |
| `MCP_TIMEOUT_SECONDS` | `90` | MCP 请求超时 |

数值限制均由环境变量设置；程序只要求配置为正整数，不在代码中设置最大值。默认 1024 MB（约 1 GiB）。若要允许更大的 ZIP，只需调高 `MAX_DOWNLOAD_SIZE_MB`。

## 流式下载机制

1. 浏览器提交任务，服务端通过 MCP 请求 `get_bulk_download_link`。
2. MCP 返回 ZIP 下载链接后，任务进入“等待下载”状态。
3. 浏览器访问下载端点，服务端打开 PlikShare 上游 HTTP 流。
4. 服务端以 `DOWNLOAD_CHUNK_SIZE_KB` 为单位读取并立即转发给浏览器。
5. 服务端在传输中累计字节数；超过 `MAX_DOWNLOAD_SIZE_MB` 时中止传输。
6. 浏览器断开时关闭上游连接并释放并发名额。

内存中只保留当前传输块和 HTTP 缓冲，不会把整个 ZIP 读入内存或写入磁盘。实际内存用量还会包含 Python、HTTP 库和并发请求的固定开销。

## 重要说明

- 下载链接只保存在服务端进程内存，不返回给浏览器。
- 下载大小上限依赖上游响应的实际字节数，不仅依赖 `Content-Length`。
- 如果上游没有提供 `Content-Length`，超限时只能在传输过程中发现；浏览器可能已经收到部分 ZIP，连接会被中止。
- 任务记录保存在进程内存，容器重启后任务会丢失。
- 本服务不再需要 `DATA_DIR`、数据卷或 NAS 挂载。
- 建议在 Cloudflare Access 或其他认证层后使用，不要直接公开暴露。

## 本地测试

```bash
python -m unittest discover -s tests -v
```
