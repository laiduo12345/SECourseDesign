# DevForum 后端

[I1-17 · #78 外链推荐与回执](INTAKE.md) 提供成员推荐、进度查询和种子行接收入口。正式入口使用 [#73 的查重策略](DEDUP.md)，在同一事务中完成地址归并、相似度判定和结果记录。

[I1-18 · #79 种子批量导入与单项复核](SEED-REVIEW.md) 提供 `POST /seed-imports`、`GET /candidates` 和 `POST /candidates/{candidateId}/decision`，覆盖种子逐行接收、`link`/`approve`/`return` 三种裁定、重放与并发。

[I1-06 · #67](https://github.com/laiduo12345/SECourseDesign/issues/67) 提供本人草稿的创建、分页查询、读取、替换和删除。已有库先按[升级说明](../db/README.md)接入草稿版本。下方的本地环境和测试命令适用于身份与草稿两个模块。

[I1-01 · #62](https://github.com/laiduo12345/SECourseDesign/issues/62) 提供注册、登录、查询会话、退出和可复用的身份校验。HTTP 约定见[身份接口](../api/reference/01-identity.md)和 [OpenAPI](../api/openapi.yaml)。下列 PowerShell 命令从仓库根目录执行，使用 Python 3.13 和 PostgreSQL 18。

数据库的 Alembic 基线、迁移连接/应用连接的环境变量和可重放 I1 样本见[数据库设计与复测](../db/README.md)。首次空库只需在仓库根目录执行 `python -m alembic -c backend/alembic.ini upgrade head`，再执行 `python -m backend.samples.i1`；不要用 `db/schema.sql` 绕过 Alembic 初始化新库。开发连接使用受限应用角色，迁移连接只在迁移命令中使用。

外链查重（URL 规范化、主地址/别名查找、标题/摘要相似度及 #78 的 `DedupPolicy` 适配器）见 [DEDUP.md](DEDUP.md)。

## 安装与单元测试

```powershell
py -3.13 -m venv backend/.venv
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
& $python -m pip install -r backend/requirements-dev.txt
& $python -m pytest -q backend/tests/identity/test_unit.py
```

已安装 uv 时，安装步骤也可使用 `uv pip install --python $python -r backend/requirements-dev.txt`。部署只需 `backend/requirements.txt`。单元测试不需要数据库，完整测试会在缺少专用连接时明确失败。

## 建立一次性本地环境

以下示例创建独立的临时容器，仅绑定本机随机端口。停止容器后其中的数据会清空。已有 #64 开发库和测试库时，跳过建库命令，分别配置应用连接和测试连接。

```powershell
$pg = "df-identity-" + [guid]::NewGuid().ToString("N")
$env:POSTGRES_PASSWORD = & $python -c "import secrets; print(secrets.token_hex(24))"
$image = 'postgres@sha256:3a82e1f56c8f0f5616a11103ac3d47e632c3938698946a7ad26da0df1334744a'
docker run -d --rm --name $pg -p 127.0.0.1::5432 --tmpfs /var/lib/postgresql -e POSTGRES_PASSWORD -e POSTGRES_DB=devforum $image
for ($i = 0; $i -lt 60; $i++) {
    docker exec $pg pg_isready -h 127.0.0.1 -U postgres -d devforum -q
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 1
}
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL did not start" }
docker exec $pg createdb -U postgres devforum_test
docker cp db/schema.sql "$($pg):/tmp/schema.sql"
docker exec $pg psql -Xq -v ON_ERROR_STOP=1 -U postgres -d devforum -f /tmp/schema.sql
docker exec $pg psql -Xq -v ON_ERROR_STOP=1 -U postgres -d devforum -c "INSERT INTO roles(code,name) VALUES ('member','Member')"
$port = (docker port $pg 5432/tcp).Split(':')[-1]
$base = "postgresql+psycopg://postgres:$($env:POSTGRES_PASSWORD)@127.0.0.1:$port"
$env:DATABASE_URL = "$base/devforum"
$env:TEST_DATABASE_URL = "$base/devforum_test"
$env:PUBLIC_ORIGIN = 'https://localhost'
$env:CSRF_SECRET = & $python -c "import secrets; print(secrets.token_urlsafe(32))"
```

仅此一次性环境使用容器管理账号。正式环境通过 #64 的迁移初始化 `member` 基础角色，应用连接使用受限账号。启动应用不会自动建表或迁移。若注册返回 `503`，核对数据库连接、表、角色和应用权限。缺少普通成员角色时整笔注册回滚。

## 运行与复验

```powershell
& $python -m pytest -q -ra backend/tests
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-proxy-headers
```

也可以在 `backend/` 目录运行 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`。内部健康检查访问 `GET http://127.0.0.1:8000/api/v1/session`，只检查 HTTP 状态和 JSON 字段，不打印令牌。浏览器通过同源 HTTPS 反向代理访问，直连上面的 HTTP 端口仅用于内部检查。不要关闭 Cookie 的 Secure 属性。

完整测试要求 `TEST_DATABASE_URL` 独立指向以 `_test` 结尾、允许创建 schema 的数据库。每个测试使用随机 schema，只把 [db/schema.sql](../db/schema.sql) 中的默认搜索路径替换为该 schema，结束后清理。测试路由 `/test/write` 只注册到测试实例。仓库已有的 `python db/verify.py` 单独检查建表约束。

停止服务后，在创建容器的 PowerShell 中运行 `docker stop $pg` 清理本次临时库。关闭该终端以清除临时环境变量。

## 配置与部署

| 环境变量 | 约定 |
| --- | --- |
| `DATABASE_URL` | 必填，格式为 `postgresql+psycopg://user:password@host/dbname`。使用 URL 编码处理特殊字符。 |
| `PUBLIC_ORIGIN` | 必填，公开 HTTPS 源，包含非默认端口，不含路径和末尾斜杠。 |
| `CSRF_SECRET` | 必填，至少 32 个字符。通过部署密钥注入，同一环境各实例保持一致。轮换后前端重新查询会话。 |
| `TEST_DATABASE_URL` | 集成测试专用，应用不会读取。 |
| `SESSION_HOURS` | 默认 8，登录时确定到期时间，刷新不续期。 |
| `RATE_WINDOW_SECONDS` | 默认 600，滚动窗口，恰好到窗口左端点的事件不计入。 |
| `REGISTRATION_LIMIT` | 每个 IP 默认 10 次符合来源、防伪和字段要求的注册请求，包含重名。 |
| `LOGIN_LIMIT` | 同 IP、同登录名默认 5 次失败。 |
| `LOGIN_IP_LIMIT` | 每个 IP 合计默认 50 次登录失败。 |

**与 #66 对接。** Uvicorn 仅向内部网络监听，Nginx 覆盖客户端提交的 `X-Forwarded-For`。有代理时去掉本地命令的 `--no-proxy-headers`，用 `FORWARDED_ALLOW_IPS` 指定受控代理地址，避免信任任意来源。应用只用框架解析出的客户端 IP。上线前核对两个客户端经过代理后仍分别计数。

**限流边界。** I1 使用单个 API 进程，重启会清空计数，多个进程不共享额度。达到上限后返回 `429 RATE_LIMITED` 和 UTC 时间 `retryAt`。被拒的请求不会延长等待。注册和登录分别计数，登录成功不占失败额度。内存计数键上限为 10,000，容量不足时新键等待清理后重试。

## 前端调用顺序

所有路径以 `/api/v1` 开头。由浏览器携带同源 Cookie 和写请求的 `Origin`，前端从最近一次会话响应读取 `csrfToken`，写入 `X-CSRF-Token`。下表使用脱敏样例。

| 操作 | 成功响应与后续动作 |
| --- | --- |
| `GET /session` | 游客得到 `200 {"csrfToken":"<已脱敏>"}`，浏览器保存独立的游客 Cookie。已登录时还会返回成员编号、角色、管辖板块和到期时间。 |
| `POST /members` | 提交 `login`、`password`，返回 `201 {"memberId":"12"}`。仍需登录。重名返回 `409 LOGIN_TAKEN`。 |
| `POST /session` | 同样提交登录名与密码。成功时签发 `df_session`，更新防伪令牌。错误凭据返回 `401 INVALID_CREDENTIALS`。 |
| `DELETE /session` | 使用登录后的令牌。返回 `204`，撤销当前会话并清除 Cookie。再次查询会话取得新的游客令牌。 |

以下为登录成功的响应体示例。

```json
{
  "csrfToken": "<已脱敏>",
  "memberId": "12",
  "roles": ["member"],
  "grantedBoards": [],
  "expiresAt": "2026-12-25T17:00:00Z"
}
```

有效会话配错防伪令牌或写请求来源不合规时返回 `403 FORBIDDEN`。受保护写入遇到无效会话时返回 `401 SESSION_EXPIRED`。输入错误为 `422 INVALID_INPUT`。错误体包含 `code` 和 `message`，例如 `{"code":"RATE_LIMITED","message":"请求超出额度，请稍后再试。","retryAt":"2026-12-25T09:10:00Z"}`。注册、登录和退出均无需 `Idempotency-Key`。

## 业务模块复用

从 `app.identity.guards` 导入 `require_member(connection, request)` 做受保护读取，导入 `require_write_member(connection, request)` 处理写请求。二者返回内部整数成员编号，失败抛出由应用统一处理的 `Rejected`。外部编号使用十进制字符串。

调用方使用 `request.app.state.engine.begin()` 管理一次事务。写入先校验来源、当前会话和防伪令牌。取得业务锁后再次使用同一连接调用写入校验，随后核对对象归属和权限。校验函数不提交事务。详见[投稿调用顺序](../docs/detail/community.md#发布时的调用顺序)。数据库只保留密码散列与会话令牌摘要，不要在日志和 PR 中记录请求体、Cookie、防伪令牌或连接串。

## 本人草稿联调

所有接口在 `/api/v1` 下。写操作均带登录后的防伪令牌和 `Idempotency-Key`。创建、读取和保存返回的版本是整数，稿号是字符串。标签按集合去重，Markdown 原样保存。仅外链稿使用 `originalUrl`、`source`、`reason`，可以分次补齐。

| 操作 | 调用示例与成功结果 |
| --- | --- |
| [新建](../api/reference/02-community.md#op-savedraft) | `POST /drafts` 提交 `{"kind":"article","bodyMarkdown":"半篇复盘"}`，返回 `201 {"draftId":"11","version":1,"updatedAt":"2026-12-17T10:00:00Z"}`。 |
| [列表](../api/reference/02-community.md#op-drafts) | `GET /drafts?limit=20` 返回 `200`。每个 `items` 元素与详情结构一致，原样传回 `nextCursor` 作为下一页的 `cursor`。末页省略游标。 |
| [读取](../api/reference/02-community.md#op-draft) | `GET /drafts/11` 返回 `200 {"draftId":"11","version":1,"state":"draft","content":{"kind":"article","bodyMarkdown":"半篇复盘"},"updatedAt":"2026-12-17T10:00:00Z"}`。 |
| [替换](../api/reference/02-community.md#op-replacedraft) | `PUT /drafts/11` 携带 `X-Draft-Version: 1` 提交完整内容，省略的旧字段会清除。返回 `200 {"draftId":"11","version":2,"updatedAt":"2026-12-17T10:05:00Z"}`。 |
| [删除](../api/reference/02-community.md#op-removedraft) | `DELETE /drafts/11` 携带 `X-Draft-Version: 2`，返回 `204`，无响应体。 |

**草稿箱（#63、#70）。** 按更新后的 OpenAPI 生成类型。只有 `draft` 可改或删除，`pending` 只读。保存、删除缺少版本头或格式无效返回 `422`。遇到 `409` 时按 `code` 处理。

- `DRAFT_VERSION_CONFLICT` 表示其他窗口已更新。保留本地输入并重读详情，确认后再编辑或删除，切勿自动用新版本覆盖。
- `DRAFT_STATE_CONFLICT` 表示稿件已进入其他状态。刷新列表并停止原操作。
- `IDEMPOTENCY_CONFLICT` 表示原键绑定了不同输入。网络超时应以原键、原版本、原内容重试。改变输入或版本后使用新键。历史回执只说明原操作已完成，当前内容以重新查询为准。

**发布与外链（#69、#78）。** 在调用方事务中用 [lock_for_write](app/drafts/service.py) 依次锁成员和本人稿件，复验会话和基础权限。调用方仍需检查类型、状态和具体资格。使用 [Receipt](app/receipts.py) 的 `replay` 和 `record` 保存原操作的结果引用，重放前先复验访问权限。只有返回 `None` 才表示未命中，删除成功回执是空对象。草稿不登记发布流水。确认送审和退回时应在同一事务推进版本，避免旧窗口在退回后重新生效。

在上文的独立测试环境中运行 `& $python -m pytest -q -ra backend/tests/drafts`，可单独复测两个账号、同账号多会话、版本冲突、写入故障回滚和接口契约。送审与发布竞争由第二个数据库连接模拟，真实发布与推荐入口分别由 #69、#78 提供。
