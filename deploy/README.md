# 从零部署 DevForum

[部署图](../models/detail/deployment.svg) · [网络与恢复设计](../docs/detail/deployment.md) · [浏览器验收](../docs/testing/i1/72/README.md)

以下命令在仓库根目录执行。基础服务为 Nginx、FastAPI 和 PostgreSQL 18。独占 443 的站点参见[常规配置](#常规配置)。

## I2 共用演示站

1. 在获授权的主机上按[共用 Nginx](SERVER.md)确认资源、DNS、TLS 和现有站点，按[审批和交付](DELIVERY.md)安装接收入口。两条分支共用一个项目和一个持久卷。
2. 推送到 `dev` 或 `main` 并通过全部检查。在 Actions 核对这一次构建的版本，批准部署后由 GitHub 将镜像直传到主机。PR 不会申请部署。
3. 按[线上演示数据](SAMPLES.md)核对首次初始化、固定源和六个真实来源。按[备份和回退](RECOVERY.md)保留第一份转储并下载至个人电脑。
4. 在 [#145 验收记录](../docs/testing/i2/145/README.md)中区分隔离演练和真实部署。线上库严禁使用下文的本机重置和独立测试命令。

<a id="local-demo"></a>

## 本机演示

准备 Python 3.11+、支持 Linux 容器的 Docker、Compose 2.24.4+ 和空闲的 8443 端口。首次运行安装本地证书依赖。演示入口使用独立项目 `devforum-demo`、数据卷 `demo_data` 和数据库 `devforum_demo`，无需配置常规站点的 `.env` 或证书。

```sh
python -m pip install "cryptography>=42"
python -m deploy.demo
python -m deploy.demo --verify
```

打开 [https://127.0.0.1:8443](https://127.0.0.1:8443)。服务仅绑定本机，浏览器可能提示自签名证书。默认共用口令在本机 `.env.demo-local/login.txt`。可在首次初始化或重置时用环境变量 `DEVFORUM_SEED_PASSWORD` 覆盖，至少 8 位。该目录还保存独立的数据库凭据和私钥，已由 Git 忽略，请勿分享或删除。

| 命令 | 对演示库的影响 |
| --- | --- |
| `python -m deploy.demo` | 构建、迁移并初始化空库。识别到已有演示批次时保留操作进度和账号口令。 |
| `python -m deploy.demo --verify` | 只读核对运行中服务的初始数据。发布、处置或账号资格随时间变化后可能报告差异。 |
| `python -m deploy.demo --reset` | **清空演示库的业务数据、会话和审计，恢复演示起点**。仅限已标记的演示库。失败时事务回滚。操作前结束当前演示，完成后刷新页面重新登录。 |
| `python -m deploy.demo --stop` | 停止演示栈，保留数据卷。 |

## 演示步骤

6 个板块共有 60 篇公开帖、33 个标签和 20 个虚构账号。建议用普通窗口和隐私窗口分别登录作者与读者。操作会修改演示库，下轮演示前可显式重置。

| 身份 | 操作与预期 |
| --- | --- |
| 游客 | 搜索 `性能`，共 29 条，默认每页 10 条。翻到第 2 页，打开帖子并返回，确认页码与焦点恢复。再选「数据库」「索引」「问答」筛出两题。重置筛选，打开「联合索引建好了」查看代码块与嵌套回复。 |
| `author` 林序、`reader` 陈默 | 作者打开草稿箱中的「雾松游标」，读者搜索无结果。作者尝试发布，按提示补选数据库板块再发布。读者按 `雾松游标` 与 `PostgreSQL` 查到唯一原帖。作者可编辑、删除此帖，读者再查。点击作者名可看个人资料及公开贡献。 |
| `expert` 周远、`asker` 苏禾 | 搜索「尚未同步」给无人回答的问题写答案。苏禾打开「游标该怎么写」，将采纳从答案 1 改为答案 3，核对只保留一个采纳标记。周远的收件箱有采纳通知。 |
| `reader`、`newbie`、`restricted` | 读者推荐 `https://www.postgresql.org/docs/current/using-explain.html?utm_source=forum#top`，与版本别名 `https://www.postgresql.org/docs/18/using-explain.html` 均指向已有原文。新号注册不足 7 天，受限账号正处于限流期，两者均不能推荐。 |
| `admin` 社区管理员 | 在「外链管理」查看批量收录和 4 条相似候选。将 CSS 英文版关联到匹配的原文编号，通过 PyTorch 入门教程，填写理由退回 asyncio 英文版。读者刷新「我的推荐回执」，退回的送审稿可再次编辑。 |
| `moderator` 数据库版主、`admin` | 在收件箱的举报队列中分别看到 3 件和 4 件。版主可填写理由隐藏代写广告并结案，也可以用已结案推广回复的**隐藏决定编号**恢复内容。读者可查案件进度、已读及归档消息。 |

## 常规配置

准备可运行 Linux 容器的 Docker 和 Compose、可用的 443 端口以及站点证书。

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

订阅采集默认关闭。启用前在 `.env` 中将 `HARVEST_HOSTS` 设为获准的公开订阅主机及跳转主机，逗号分隔。执行 `docker compose --profile harvest up -d --wait worker` 启动同版镜像，执行 `docker compose --profile harvest stop worker` 单独停机。升级时先停 worker、重建 API，再按需启动 worker。详见 [I2 采集部署与隔离验证](../docs/testing/i2/137/README.md)。

仅在隔离的 I1 验收环境运行下列[小样本](../db/README.md)命令。正式站点和上述本机演示库均不导入此样本。

```sh
docker compose exec -T -w /srv api python -m backend.samples.i1
docker compose exec -T -w /srv api python -m backend.samples.i1 --verify
```

`docker compose down` 停止服务并保留 `pgdata`。再次启动沿用原数据卷。不要添加 `-v`。验收时隐藏 Cookie、令牌和口令。

用[双账号脚本](../docs/testing/i1/72/README.md#复现方法)演示权限隔离、重启恢复与重放。性能验证使用[独立压测样本](../backend/perf/README.md)，分别查看最新列表和组合检索的 P95 及 5xx 比例。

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
