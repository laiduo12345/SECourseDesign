# I1 同源环境 · #66

双账号投稿、检索和恢复验收见 [#72 首演候选记录](../docs/testing/i1/72/README.md)和[本机复现说明](../docs/testing/i1/72/rerun.md)。脚本使用随机 Compose 项目、临时证书和专用数据卷，无需修改本地 `.env`。

前端入口、锁文件和迁移已合入。Web 构建使用 npm ci 和 npm run build。API 启动时通过 Alembic 创建基线和受限角色，迁移结束后移除进程中的迁移连接变量，再启动 Uvicorn。空库还需创建板块才能发帖。

复制 .env.example 为 .env。POSTGRES_PASSWORD 设置为独立随机密码。MIGRATION_DATABASE_URL 使用初始化管理员，DATABASE_URL 使用受限业务角色，格式为 postgresql+psycopg://用户:编码后的密码@db:5432/devforum。PUBLIC_ORIGIN 设为实际 HTTPS 源。将对应域名的证书链和私钥放在 deploy/tls/fullchain.pem 和 privkey.pem。不要提交环境文件或密钥。

用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成独立的 CSRF_SECRET，至少 32 字符，同一环境重建时保持一致。不要把输出写入仓库或流水线日志。

Nginx 覆盖 X-Forwarded-For。Uvicorn 只信任该代理在 edge 上的固定地址 WEB_EDGE_IP。若默认网段冲突，同时调整 EDGE_SUBNET、WEB_EDGE_IP 和 API_EDGE_IP，确保两个服务地址不同、属于该网段且未占用。用两个不同源地址通过代理验证注册限流独立计数。

安装 `backend/requirements-dev.txt` 后，可从根目录运行 `python -m deploy.check_compose`。它使用临时配置验证配置传递、真实 API 入口、匿名会话和代理识别，无需启动三服务。

1. 在根目录运行 docker compose config --quiet，随后 docker compose up -d --build --wait。数据库就绪后执行迁移，匿名会话可读后启动 Web。
2. docker compose ps 核对仅 web 发布 443。内部 api:8000、db:5432。用 curl -i https://localhost/api/v1/session 核对 JSON，访问 /api/v1/missing 应为 API 错误。刷新前端详情路由，确认页面可用。
3. 在浏览器注册、登录、刷新。执行 docker compose up -d --force-recreate api web --wait 后验证原账号和样本，再退出。docker compose stop api 时 API 应返回 503 JSON，docker compose start api 恢复。
4. docker compose down 停止并保留 pgdata。测试记录使用提交号、状态码和耗时，剔除 Cookie 与令牌。

应用 CI 与 #53 的设计检查并行，运行配置检查、后端测试、前端类型及构建检查并构建两份镜像。下列浏览器验收单独执行。

## 真实浏览器验收（#66、#76、#21）

只在独立测试环境运行。脚本创建三个随机账号及一条问题，带 `--recreate` 时还会暂停 API 并重建应用容器。以下命令从仓库根目录执行，要求已按上文准备独立的 .env 和 localhost 测试证书，443 空闲，使用空白数据卷。只在首次初始化时插入板块，样本使用板块 1。

```sh
export COMPOSE_PROJECT_NAME=devforum2453356i1
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
docker compose exec -T db psql -U postgres devforum -c "INSERT INTO boards(name) SELECT 'I1' WHERE NOT EXISTS (SELECT FROM boards) RETURNING id"
npm install --prefix ../i1-tools playwright@1.66.1
export NODE_PATH="$PWD/../i1-tools/node_modules"
../i1-tools/node_modules/.bin/playwright install chromium
node deploy/smoke.cjs --recreate
docker compose down
```

Windows PowerShell 使用 `$env:COMPOSE_PROJECT_NAME='devforum2453356i1'` 和 `$env:NODE_PATH="$PWD/../i1-tools/node_modules"`。已安装 Edge 时设置 `$env:BROWSER_CHANNEL='msedge'` 即可跳过 Chromium 下载。脚本把两张截图写到当前目录。反复注册会触发限流，等待窗口结束再试。移除 `--recreate` 可跳过停机和重建。

### 2026-12-27 实测记录

基于 dev 的 `94264c2` 加本次代理超时修复，使用 Docker Desktop、PostgreSQL 18、Edge 和 Playwright 1.66.1。Docker Hub 拉取超时，构建前从 public.ecr.aws/docker/library 获取同名 Node、Python 和 Nginx 官方基础镜像并在本地打上 Dockerfile 使用的标签。

| 检查 | 结果 |
| --- | --- |
| 空卷启动与端口 | 仅 web 发布 443/tcp，api:8000 与 db:5432 没有宿主端口。匿名 GET /api/v1/session 返回 JSON 和防伪令牌，无成员标识。 |
| HTTPS 同源 | 三个隔离浏览器上下文在 https://localhost 注册并登录。发布问题后直接刷新 /posts/{id}，详情与讨论可读。 |
| 树与重放 | 根评论和第一条答案各用同一请求键重放一次，回执相同。页面显示两条父子评论、两条独立答案。脚本和事件属性样本作为文字显示，未创建对应元素。 |
| 采纳 | 先选答案 1，再改为答案 2。两次都只有一个采纳标记，追问保留。重建后仍选中答案 2。 |
| 故障与恢复 | 初次停止 API 后请求超过 12 秒。将解析和连接超时分别限制为 2 秒和 3 秒后，10 秒测试窗口内收到 503 JSON 和 UNAVAILABLE。重建 api、web 并复用 db 后，原会话可读，未知 API 返回 404 JSON，退出后会话无成员标识。 |

[首次采纳截图](evidence/first-answer.png) · [改选截图](evidence/discussion.png)

回归命令为 `python -m deploy.check_compose`、`python -m pytest -q backend/tests/community`（独立 PostgreSQL 18 测试库，46 项通过）及 frontend 下的 `npm test`（14 项通过）和 `npm run build`。社区测试包含跨帖父评论、锁帖、写入重放与成功流水数量检查。
