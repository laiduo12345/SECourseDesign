# 从零部署 DevForum

[部署图](../models/detail/deployment.svg) · [网络与恢复设计](../docs/detail/deployment.md) · [浏览器验收](../docs/testing/i1/72/README.md)

准备可运行 Linux 容器的 Docker 和 Compose、可用的 443 端口以及站点证书。以下命令在仓库根目录执行。基础服务为 Nginx、FastAPI 和 PostgreSQL 18。

## 配置

1. 复制 `.env.example` 为 `.env`。设置独立随机的 `POSTGRES_PASSWORD`。`MIGRATION_DATABASE_URL` 用初始化管理员，`DATABASE_URL` 用受限角色 `app`。二者均按 `postgresql+psycopg://用户:编码后的密码@db:5432/devforum` 填写。
2. `PUBLIC_ORIGIN` 填写实际 HTTPS 源，例如 `https://localhost`。将对应域名的证书链和私钥放在 `deploy/tls/fullchain.pem`、`deploy/tls/privkey.pem`。本机测试需让客户端信任测试证书。禁止提交环境文件或密钥。
3. 用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成独立的 CSRF_SECRET，至少 32 字符，同一环境重建时保持一致。不要把输出写入仓库或流水线日志。

Nginx 覆盖 X-Forwarded-For。Uvicorn 只信任该代理在 edge 上的固定地址 WEB_EDGE_IP。若默认网段冲突，同时调整 EDGE_SUBNET、WEB_EDGE_IP 和 API_EDGE_IP，确保两个服务地址不同、属于该网段且未占用。用两个不同源地址通过代理验证注册限流独立计数。

安装 `backend/requirements-dev.txt` 后，可从根目录运行 `python -m deploy.check_compose`。它使用临时配置验证配置传递、真实 API 入口、匿名会话和代理识别，无需启动三服务。

## 启动与恢复

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

仅 web 对外发布 443。数据库就绪后 API 容器先执行 Alembic 迁移，移除迁移连接变量，再启动 Uvicorn。对外检查 `GET /api/v1/session` 返回 JSON，未知 API 路径应返回 404 JSON。升级已有库前先备份，见[数据库说明](../db/README.md)。

全新演示库需先准备板块。仅在隔离演示环境运行下列[合成样本](../db/README.md)命令，正式站点不要导入演示账号。

```sh
docker compose exec -T -w /srv api python -m backend.samples.i1
docker compose exec -T -w /srv api python -m backend.samples.i1 --verify
```

`docker compose down` 停止服务并保留 `pgdata`。再次启动沿用原数据卷。不要添加 `-v`。验收时隐藏 Cookie、令牌和口令。

## 演示步骤

1. 作者保存带关键词的私稿。读者在另一会话中按词检索，并尝试按编号访问。预期无搜索结果，直接访问返回 404。
2. 作者发布后，读者按关键词、板块与标签定位原帖。使用符合资格的账号推荐站外地址，再带锚点重投，核对两次回执指向同一帖子。
3. 提问者采纳答案再改选，确认只保留一个当前标记。按[治理测试](../docs/testing/story-acceptance.md#治理与通知)演示举报、隐藏与恢复。
4. 用[双账号脚本](../docs/testing/i1/72/README.md#复现方法)演示权限隔离、重启恢复与重放。性能验证使用[独立压测样本](../backend/perf/README.md)，分别查看最新列表和组合检索的 P95 及 5xx 比例。

## 独立问答回归

先停止占用 443 的其他演示服务。只在独立测试环境运行。脚本创建三个随机账号及一条问题，带 `--recreate` 时还会暂停 API 并重建应用容器。以下命令从仓库根目录执行，要求已按上文准备独立的 .env 和 localhost 测试证书，443 空闲，使用空白数据卷。只在首次初始化时插入板块，样本使用板块 1。

```sh
export COMPOSE_PROJECT_NAME=devforum_discussion_test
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

Windows PowerShell 使用 `$env:COMPOSE_PROJECT_NAME='devforum_discussion_test'` 和 `$env:NODE_PATH="$PWD/../i1-tools/node_modules"`。已安装 Edge 时设置 `$env:BROWSER_CHANNEL='msedge'` 即可跳过 Chromium 下载。脚本把两张截图写到当前目录。反复注册会触发限流，等待窗口结束再试。移除 `--recreate` 可跳过停机和重建。

API 停机时应收到 503 JSON，重建 api 和 web 后应能读取原会话和采纳记录。结果见[浏览器回归](../docs/testing/story-acceptance.md#浏览器与数据库回归)。
