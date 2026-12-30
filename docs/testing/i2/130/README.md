# I2-K01　公共契约与复位验收

[任务 #130](https://github.com/laiduo12345/SECourseDesign/issues/130) · [Story #13](https://github.com/laiduo12345/SECourseDesign/issues/13) · [Story #17](https://github.com/laiduo12345/SECourseDesign/issues/17) · [需求差异与评审](../../../requirements-changes.md) · [OpenAPI](../../../../api/openapi.yaml)

前端可直接用下表的 JSON 编写模拟响应。后端和测试人员可复位到同一初态。每个 JSON 顶层键表示一个场景，`operationId` 对应 OpenAPI，`actor` 指定身份，`params` 合并路径与查询参数，`body` 为请求体，`status` 和 `response` 为预期 HTTP 结果。请求头仍遵循[会话与幂等规则](../../../../api/README.md)，重放场景共用 `idempotencyKey`。

## 契约差异与开发边界

| 样例 | 需求及设计 | 本次核对 | 后续行为验收 |
| --- | --- | --- | --- |
| [sources.json](../../../../api/examples/i2/sources.json) | FR / UC-08、09、10，DD-02 | `domain` 表示技术领域，主机解析自 `feedUrl`。新增 `defaultBoardId`，信誉为 0～100 的整数。覆盖成功、重放、403、409、422 | #134 配置，#137 采集，#138 分流，#151 页面。新建样例从空来源集开始 |
| [intake.json](../../../../api/examples/i2/intake.json) | FR / UC-10、21，NFR-07，DD-02 | 现有管理员 `candidates` 增加按回执排序的 `inputs`。与真实 `audit` 交叉核对。批次明细在 `receipt` 外保留 `candidateId` | #135 批次读取，#140 补链、合并与批审，#153 管理页面 |
| [votes.json](../../../../api/examples/i2/votes.json) | FR / UC-11，AC-03、AT-03，DD-03 | `VoteResult.direction` 同时用于回执和 `Post.myVote`。给出改向、撤回、换人、资格不足和禁言样例 | #139 投票事务与详情真实回读，后续组件联调 |
| [featured.json](../../../../api/examples/i2/featured.json) | FR / UC-12、13，DD-03 | 通过时只填公开的 `reason`。恢复时沿 `approval_id` 取原批准文字，`featureReason` 与外链投稿理由分开 | #142 决定，#143 榜单，#148、#154 页面 |

后端在 [factory.py](../../../../backend/app/factory.py) 注册路由。沿用 [intake/routes.py](../../../../backend/app/intake/routes.py) 的采集审核入口、[reading/routes.py](../../../../backend/app/reading/routes.py) 的帖子读取和 [governance.py](../../../../backend/app/governance.py) 的审计入口。新业务模块按操作名唯一注册。前端统一经 [client.ts](../../../../frontend/src/api/client.ts) 使用 [生成类型](../../../../frontend/src/api/schema.d.ts)，管理页面在 [router/index.ts](../../../../frontend/src/router/index.ts) 衔接已有 `/admin/intake`。模拟响应不会注册为线上路由。

### 来源分流预期

分别从相同初态读取 RSS 和 Atom 的第一条全新文章，避免前一轮发布干扰查重。前提是技术领域符合配置、资料完整、质量合格且没有重复。新来源仅允许 `review`。已存在的来源在更新中省略板块则保留，显式 `null` 清空，错误编号拒绝写入。历史来源不猜测板块。

| 来源 ID | 策略与信誉 | 默认板块 | 预期 |
| --- | --- | --- | --- |
| 1 / 2 | auto，80 | 后端 / 运维 | 分别常规发布到两个板块，不自动加精 |
| 3 | auto，79 | 后端 | 待审，79 是合法配置 |
| 4 | review，95 | 后端 | 待审 |
| 5 | 停用，100 | 后端 | 下轮不拉取，旧候选不可直接通过 |
| 6 | auto，80 | 无 | 待审，补齐板块再判断 |

已知规范地址或别名关联原记录，疑似重复或缺链接转人工。相似度阈值 0.80 与来源信誉 80 分分别判定。以上是 #138 的预期输出，K01 仅验证输入、数据关系与契约。

## 独立环境复位

在仓库根目录使用独立的 PowerShell 会话、Docker、Python 3.13 和 PostgreSQL 18。以下命令新建一次性容器，端口只绑定本机。不要使用 I1 卷或演示库连接。保留变量至复验结束，口令不得写入提交或截图。

```powershell
py -3.13 -m venv backend/.venv
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
& $python -m pip install -r backend/requirements-dev.txt -r .github/requirements-ci.txt
$pg = "df-i2-" + [guid]::NewGuid().ToString("N")
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
$env:DEVFORUM_SEED_PASSWORD = [guid]::NewGuid().ToString("N")
docker run -d --rm --name $pg -p 127.0.0.1::5432 -e POSTGRES_PASSWORD -e POSTGRES_USER=devforum_i2_owner -e POSTGRES_DB=devforum_i2 postgres:18
if ($LASTEXITCODE) { throw "无法启动 I2 容器" }
for ($n = 0; $n -lt 60; $n++) {
    docker exec $pg pg_isready -h 127.0.0.1 -U devforum_i2_owner -d devforum_i2 -q
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 1
}
if ($LASTEXITCODE) { throw "I2 数据库未就绪" }
docker exec $pg createdb -U devforum_i2_owner devforum_test
$port = (docker port $pg 5432/tcp).Split(':')[-1]
$server = "127.0.0.1:$port"
$owner = "postgresql+psycopg://devforum_i2_owner:$($env:POSTGRES_PASSWORD)@$server"
$env:MIGRATION_DATABASE_URL = "$owner/devforum_i2"
$env:TEST_DATABASE_URL = "$owner/devforum_test"
$env:DATABASE_URL = "postgresql+psycopg://devforum_i2_app:$([guid]::NewGuid().ToString('N'))@$server/devforum_i2"
& $python -m alembic -c backend/alembic.ini upgrade head
if ($LASTEXITCODE) { throw "迁移失败" }
& $python -m backend.samples.i2
if ($LASTEXITCODE) { throw "初次装载失败" }
```

首次装载要求业务表为空。后续只在明确要丢弃 **该独立 I2 样本库的全部练习数据** 时使用 `--reset`。脚本限定库名、真实角色、模式、版本和种子标记。复位只清空白名单表并重置序列，保留角色表和迁移历史。任何写入或清单比较失败时整个事务回滚。

```powershell
$checks = foreach ($round in 1..2) {
    $reset = & $python -m backend.samples.i2 --reset
    if ($LASTEXITCODE) { throw "第 $round 轮复位失败" }
    $verified = & $python -m backend.samples.i2 --verify
    if ($LASTEXITCODE -or $reset -cne $verified) { throw "第 $round 轮核验失败" }
    $verified
}
if ($checks[0] -cne $checks[1]) { throw "初态不一致" }
$checks[0]
```

只读核验可单独运行 `python -m backend.samples.i2 --verify`。复验结束后在同一会话运行 `docker stop $pg` 释放本次容器。自动化测试仅使用独立的 `_test` 库及随机模式。

## 初态与追溯

[脱敏清单](../../../../backend/samples/fixtures/i2/manifest.json) 记录两轮复位应得到的逐项值。[种子数据](../../../../backend/samples/fixtures/i2/seed.sql) 给出每条关系。时间戳以 UTC 秒表示，来源、投票和公开帖行的列顺序见 [manifest](../../../../backend/samples/i2.py)。

- 11 个账号共用本次环境生成的测试口令。`admin` 管理全站，`moderator` 只管后端板块。帖子 1、2 分别用于板块内外核验。另有 `reader1`～`reader3`、`rookie`、`boundary`、`limited`、`trusted`、`muted`、`banned`。
- 2 个板块、6 个来源、5 个批次、3 个候选、7 份回执。用 `backend.samples.i2.feed_bytes(url)` 读取本地 [RSS](../../../../backend/samples/fixtures/i2/feed.rss) 或 [Atom](../../../../backend/samples/fixtures/i2/feed.atom)，未知 URL 报错。两份文件共用新文章，已知原文和别名指向帖子 6。
- 候选 1 的四份回执依次来自批次 1、批次 2、成员 3 和批次 3。初次均为待审，当前都关联原文 1。查询 `GET /api/v1/audit?targetKey=candidate/1` 可见经办人 1、时间、前后状态及理由。自动发布示例按 `taskKey=harvest/5` 查询。候选 2 待补链，候选 3 来自种子批次。成员 3 只能读取本人的回执 3。
- 6 篇公开帖，共 5 张有效正评。帖子 1 有两票，帖子 2 无票，帖子 3 有三票并已恢复精选，帖子 4 待选，帖子 5 缺旧批准记录，帖子 6 为已知外链。旧帖缺可信公开理由时仍保留帖子，省略该字段。

### #17 的验收边界

注入 `FixtureClock().now`，初态 T 为 `2026-12-30T00:00:00Z`。`boundary` 恰好注册满 7 天，`rookie` 还差一秒。用同一时钟对象的 `advance(1)` 推进一秒。时钟只供测试注入，启动普通服务不会冻结系统时间。

I2 的 AC-03 使用 T−180 秒和 T−90 秒的两张正评。#139 在 T 提交第三票并重试，联调应得到三票、一个候选，未经管理员批准不加精。FR-19 的 0、20、59 秒第三票待复核属 I3 的 AT-11。K01 不验收集中投票，不据此关闭 #17，不创建 K12。

## 复验与交付

```powershell
& $python api/verify.py
& $python docs/design/check_design.py
& $python docs/testing/check_cases.py
& $python db/verify.py
& $python -m deploy.check_compose
& $python -m pytest -q backend/tests
Push-Location frontend
npm ci
npm run types
git diff --exit-code -- src/api/schema.d.ts
npm test
npm run build
Pop-Location
```

[契约测试](../../../../backend/tests/test_i2_contract.py) 校验请求、状态码、响应和跨响应关系。[样本测试](../../../../backend/tests/db/test_i2_samples.py) 比较真实管理员响应，验证普通成员拒绝访问、两轮复位、故障回滚和误连保护。[迁移测试](../../../../backend/tests/db/test_i1_db.py) 覆盖空库、未登记旧库、#67/#74 以前的结构、已登记的 I1 和重复升级。遇到越界信誉先保留原值，核对报告的来源编号后再迁移。

PR 应分别列出本地实测、CI、业务待联调项以及人工评审意见与处理。Codex 辅助编写契约、代码、测试和说明，业务范围、评审和放行由团队成员确认。
