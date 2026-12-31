# DevForum 后端

[API 契约](../api/README.md) · [数据库迁移与样本](../db/README.md) · [外链、查重与复核](INTAKE.md) · [部署](../deploy/README.md)

以下 PowerShell 命令从仓库根目录执行，使用 Python 3.13 和 PostgreSQL 18。持久库用 Alembic 初始化或升级。下方临时容器只用于隔离测试。

## 安装与单元测试

```powershell
py -3.13 -m venv backend/.venv
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
& $python -m pip install -r backend/requirements-dev.txt
& $python -m pytest -q backend/tests/identity/test_unit.py
```

已安装 uv 时，安装步骤也可使用 `uv pip install --python $python -r backend/requirements-dev.txt`。部署只需 `backend/requirements.txt`。单元测试不需要数据库，完整测试会在缺少专用连接时明确失败。

## 建立一次性本地环境

以下示例创建独立的临时容器，仅绑定本机随机端口。停止容器后其中的数据会清空。已有开发库和测试库时，跳过建库命令，分别配置应用连接和测试连接。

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
$port = (docker port $pg 5432/tcp).Split(':')[-1]
$base = "postgresql+psycopg://postgres:$($env:POSTGRES_PASSWORD)@127.0.0.1:$port"
$env:DATABASE_URL = "$base/devforum"
$env:MIGRATION_DATABASE_URL = $env:DATABASE_URL
& $python -m alembic -c backend/alembic.ini upgrade head
$env:TEST_DATABASE_URL = "$base/devforum_test"
$env:PUBLIC_ORIGIN = 'https://localhost'
$env:CSRF_SECRET = & $python -c "import secrets; print(secrets.token_urlsafe(32))"
```

仅此一次性环境使用容器管理账号。正式环境通过迁移初始化 `member` 基础角色，应用连接使用受限账号。启动应用不会自动建表或迁移。若注册返回 `503`，核对数据库连接、表、角色和应用权限。缺少普通成员角色时整笔注册回滚。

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

**代理配置。** Uvicorn 仅向内部网络监听，Nginx 覆盖客户端提交的 `X-Forwarded-For`。有代理时去掉本地命令的 `--no-proxy-headers`，用 `FORWARDED_ALLOW_IPS` 指定受控代理地址，避免信任任意来源。应用只用框架解析出的客户端 IP。上线前核对两个客户端经过代理后仍分别计数。

**限流边界。** I1 使用单个 API 进程，重启会清空计数，多个进程不共享额度。达到上限后返回 `429 RATE_LIMITED` 和 UTC 时间 `retryAt`。被拒的请求不会延长等待。注册和登录分别计数，登录成功不占失败额度。内存计数键上限为 10,000，容量不足时新键等待清理后重试。

## 会话与写入

浏览器先调用 [`GET /api/v1/session`](../api/reference/01-identity.md#op-session)。同源写请求使用浏览器的 Cookie、Origin 与最近一次会话的 `X-CSRF-Token`。登录、注册或退出后更新令牌，退出时清除成员数据。令牌错误返回 403，受保护请求的会话失效返回 401。不要对失败写入自动换键重试。

从 `app.identity.guards` 导入 `require_member(connection, request)` 做受保护读取，导入 `require_write_member(connection, request)` 处理写请求。二者返回内部整数成员编号，失败抛出由应用统一处理的 `Rejected`。外部编号使用十进制字符串。

调用方使用 `request.app.state.engine.begin()` 管理一次事务。写入先校验来源、当前会话和防伪令牌。取得业务锁后再次使用同一连接调用写入校验，随后核对对象归属和权限。校验函数不提交事务。详见[投稿调用顺序](../docs/detail/community.md#发布时的调用顺序)。数据库只保留密码散列与会话令牌摘要，不要在日志和 PR 中记录请求体、Cookie、防伪令牌或连接串。

## 草稿、发布与讨论

- [草稿接口](../api/reference/02-community.md#op-savedraft)用字符串稿号和整数版本。仅 `draft` 可修改，`pending` 只读。保存、删除和发布使用 `X-Draft-Version`。缺少版本或格式错误返回 422，冲突返回 409 并保留本地输入供作者对照。
- `lock_for_write` 先锁成员，再锁稿件。回执、状态和成功流水一同提交。响应丢失时按原键、版本和内容重试，改变请求必须换键。重放前重新检查访问权限。`Receipt.replay` 仅在未命中时返回 `None`，删除成功回执为空对象。
- 成员外链在归并后调用 `community.publish`，种子走 `community.publish_seed`。已发布帖的修改与删除使用详情版本和 `X-Post-Version`。采纳按 `adoption/{adoptionId}` 生成事件键，旧回执不改变当前采纳。
- [社区测试](tests/community/)覆盖发布、采纳和竞争写入。根目录运行 `python -m pytest -q backend/tests/community backend/tests/drafts`。

## 阅读与检索

[公开目录](../api/reference/02-community.md#op-posts)不包含私稿独有标签。公开查询和详情均重新检查原帖可见性，不可读返回 404。站内正文来自 `bodyMarkdown`，外链只展示公开版本摘要及原文信息。

例如 `GET /api/v1/posts?entry=board&boardId=1&kind=question&tag=PostgreSQL&limit=20` 只返回满足全部条件的帖子。翻页时保持筛选、排序和页大小不变，用 `URLSearchParams` 传回原始 `nextCursor`，末页无游标。规则见 [ADR-04](../docs/adr/ADR-04-search-authorization.md)。

运行 `python -m pytest -q backend/tests/reading backend/tests/intake/test_public_reading.py` 验证同刻排序、标签去重和原文版本可见性。

## 发布精选榜单

管理员批准后，帖子取得入榜资格。每次要更新榜单时，在已启动的 Compose 环境执行一次下列命令。将示例发布键换成本次发布的唯一标识，失败重试沿用同一个键。可由外部调度器调用，仓库未设固定频率。

```sh
docker compose exec -T api python -m app.featured_lists home-20261230-0800 --limit 20
```

命令输出榜单编号。省略 `--limit` 时选取全部合格帖。按上海日期计算首个成功发布的榜单，空榜也消耗当日首榜。管理员恢复原精选后，仍在当前榜单的原位置可再次展示，其他合格帖等待下一次发布。

`GET /api/v1/posts?entry=featured&sort=rank` 只读最近一版。读时重新检查原帖是否公开、是否仍为精选和当前读者的个人过滤。榜单切换后请从第一页重新取游标。详见[固定时钟与接口、数据库对照](../docs/testing/i2/143/README.md)。
