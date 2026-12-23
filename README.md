# PlikShare Export Web

**当前版本：0.2.1**

轻量级 PlikShare 批量 ZIP 导出网页。用户粘贴 PlikShare 文件访问 URL（每行一个），后端提取工作空间 ID 和 `fileId`，通过 Agent MCP 调用 `get_bulk_download_link`，下载 ZIP 并提供浏览器下载。

## 0.2.1 更新

- 增加 GitHub Actions：推送代码后自动运行单元测试并构建容器镜像。
- 自动发布 `linux/amd64` 和 `linux/arm64` 多架构镜像到 GitHub Container Registry（GHCR）。
- 推送 `v*.*.*` 格式标签时，自动创建 GitHub Release，并附带干净的源码 ZIP。
- 增加基于预构建镜像的 Compose 部署方式，同时保留本地源码构建方式。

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

### 1. 创建 GitHub 仓库

将项目推送到 GitHub 仓库，默认分支使用 `main` 或 `master`。无需配置额外的 PAT；工作流使用仓库自动提供的 `GITHUB_TOKEN` 发布 GHCR 镜像。请在仓库 Settings → Actions → General 中确认允许 Actions 创建和发布 Packages（通常默认允许）。

### 2. 自动构建规则

| 触发条件 | 自动操作 |
|---|---|
| Pull Request 到 main/master | 安装依赖、运行测试 |
| 推送 main/master | 测试通过后构建并推送多架构镜像，默认分支同时更新 `latest` |
| 推送版本标签，例如 `v0.2.1` | 构建带版本标签的镜像，并创建 GitHub Release，附加源码 ZIP |

镜像地址格式：`ghcr.io/你的GitHub用户名/仓库名`。标签包括分支名、版本号、`sha-提交短哈希`；默认分支另有 `latest`。

### 3. 发布新版本

版本号更新后提交代码并推送标签，例如：

```bash
git add .
git commit -m "Release v0.2.1"
git push origin main
git tag v0.2.1
git push origin v0.2.1
```

GitHub Actions 完成后，可在仓库 Packages 页面查看镜像，在 Releases 页面下载源码包。若仓库为私有，GHCR 镜像默认也可能是私有；首次部署前需要在目标主机登录 GHCR。可在 GitHub Package 设置中将镜像可见性改为 Public，以便无需登录拉取。

## 首次部署（推荐：拉取 GHCR 镜像）

1. 从源码包中解压 `compose.yaml` 和 `.env.example`，复制 `.env.example` 为 `.env`。
2. 编辑 `.env`，至少填写：
   - `GHCR_IMAGE=ghcr.io/你的GitHub用户名/仓库名:latest`
   - `PLIKSHARE_AGENT_TOKEN=你的Agent Token`
   - 确认 `PLIKSHARE_BASE_URL` 和 `PLIKSHARE_MCP_URL`。
3. 确认 Agent 已获准访问目标文件，并启用了 `get_bulk_download_link`。
4. 如果 GHCR 镜像为私有，在部署主机执行 `docker login ghcr.io -u 你的GitHub用户名`，使用具有 `read:packages` 权限的 GitHub Token 作为密码。不要把 Token 写入项目文件或提交到 Git。
5. 执行：

```bash
docker compose pull
docker compose up -d
```

6. 访问 `http://服务器IP:8080`。

更新镜像：

```bash
docker compose pull
docker compose up -d
```

### 本地源码构建部署

如果不想从 GHCR 拉取镜像，可在项目目录执行：

```bash
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

此方式使用本地 Dockerfile 构建，不需要 GHCR 登录。

## MCP 调用

调用 `get_bulk_download_link` 时传入：
- `workspaceExternalId`：从 URL 的 `/workspaces/{workspaceId}/` 提取。
- `fileExternalIds`：从 URL 的 `fileId` 查询参数提取的文件 ID 数组。

MCP 工具的 `fileExternalIds` 支持 `array` 或 `array|null` 类型。ZIP 下载链接只在服务端处理，不返回给浏览器页面。

## 默认配置

- MCP：`https://plikshare.serverhupo.pp.ua/mcp`
- Agent Token：仅从 `.env` 读取
- 容器端口：8080
- 单实例任务队列：同时执行 1 个任务
- 单次最多 500 个文件
- ZIP 默认保留 24 小时
- 暂不解析文件夹链接

## 反向代理与安全

NPM 上游指向 Docker 主机 IP:8080，域名建议 `export.serverhupo.pp.ua`。应用没有独立登录系统，建议在 Cloudflare Access 限制允许访问的邮箱，不要直接公开暴露。

## 当前版本限制

任务状态保存在进程内存，容器重启后任务记录会丢失；ZIP 文件保存在 `data/`，在任务过期清理时删除。若 Agent 对工具调用要求审批，当前版本尚未实现审批轮询，需要在后续版本中增加审批流程。

## 本地测试

```bash
python -m unittest discover -s tests -v
```
