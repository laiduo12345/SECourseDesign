# I2-K07 精选提名、裁定和入选通知

[#142](https://github.com/laiduo12345/SECourseDesign/issues/142) · [FR-12、FR-20 / UC-12](../../../srs.md) · [DD-03](../../../detail/curation.md) · [接口](../../../../api/reference/04-curation.md) · [测试代码](../../../../backend/tests/curation/test_features.py) · [受测提交 eb3a156](https://github.com/laiduo12345/SECourseDesign/commit/eb3a156053eaccd75412d831921679fda1f8d461)

## 资格和权限

[固定样本](../../../../backend/samples/fixtures/i2/seed.sql)以 T = `2026-12-30T00:00:00Z` 为起点。每个测试独立建库内模式，使用真实 PostgreSQL 事务和 FastAPI TestClient，账号之间各自登录。

| 身份或条件 | 提名公开帖 | 查询候选与裁定 |
| --- | --- | --- |
| 未登录 | 401 | 401 |
| 注册不足 168 小时、限流、禁言或封禁 | 403 | 无管理员权限时 403 |
| 普通成员或刚满 168 小时但无合格贡献 | 403 | 403 |
| 已满 168 小时，单篇本人公开贡献收到至少 3 张有效正评 | 200，返回候选编号 | 403 |
| 版主 `moderator` | 1 号板块 200，越区 403 | 403 |
| 管理员 `admin` | 可主动遴选，仍须先建立候选 | 200，理由必填 |

成员距注册满 168 小时还差 1 秒时，即便已有符合条件的贡献，提名也返回 403。推进 1 秒后成功。加入持续 2 秒的限流后，同键重放被拒，依赖该提名的批准返回 409。限流结束后重放返回原候选，管理员可以批准。

## 队列与决定样例

以下请求使用同源会话。两个写请求各用独立的 `Idempotency-Key` 和本次会话的 `X-CSRF-Token`。每组从原始样本开始，候选编号、决定编号取实际返回值。

| 顺序 | 操作者与接口 | 数据和结果 |
| --- | --- | --- |
| 1 | trusted · `POST /api/v1/posts/2/nominations` | `{"reason":"复现了文中步骤"}`。2 号帖尚无票，返回 `candidateId`。同一成员再次提名沿用原候选，每轮每人保留一份提名。 |
| 2 | admin · `GET /api/v1/feature-candidates?state=candidate&limit=2` | 按帖子编号分页。核对 `post`、`basis`、`positiveVotes`、`negativeVotes` 和 `decisionHistory`。切换状态时清空游标。原帖从 `GET /api/v1/posts/2` 打开。 |
| 3 | admin · `POST /api/v1/posts/2/feature-decisions` | `{"action":"approve","reason":"实测可复现"}`。返回 `decisionId` 和 `featureState=featured`。批准理由公开，收件人是原帖作者 reader1。 |
| 4 | admin · `POST /api/v1/posts/4/feature-decisions` | 对预置候选提交 `{"action":"return","reason":"内部退回理由"}`。原帖保持公开，推荐状态回到 `normal`。新一轮队列可查看历史裁定，公众看不到退回理由。 |

## 实测记录

| 场景 | 观测结果 |
| --- | --- |
| AT-03 候选部分 | 1 号帖已有 T−180 秒和 T−90 秒两票。限流成员提交后仍为 2 票，reader3 投票及重试后为 3、3。只有 1 个候选，批准前精选列表为空。 |
| 并发入池及裁定 | 版主、高信誉成员和第三票同时提交，1 个候选、2 条提名。两名管理员并发批准，分别返回 200、409。胜方重放后决定、批准审计、裁定回执、事件、作者收件记录各 1 条。 |
| QT-02 权限与失效 | 等待帖锁期间退出、撤销管理员角色、撤销提名人的贡献依据，裁定分别返回 401、403、409。均未写入决定、回执和通知。版主失去管辖、正评不足且无合格提名、低评达 3 票都不能批准。 |
| 撤回、隐藏和删除 | 仅靠三票入池的候选在撤票后关闭。存在独立合格提名时仍可批准。隐藏或删除后裁定返回 404，恢复后必须重新入池。 |
| 退回和重放 | 已退回的 4 号帖可常规阅读，作者未收到入选通知。重放旧提名不重开，重放旧退回不会关闭新一轮。决定关联原候选，审计记录原帖版本、前后推荐状态、票数、裁定人、时间及理由。 |
| 入选消息 | 1 号帖于 T+7 秒获批。作者首次收件 1 条，已读并归档后重放同一决定，未读仍为 0，归档仍为 1。事件键为 `featured/{decisionId}`。帖子隐藏后不再返回标题与跳转编号。无站内作者的 6 号采集帖保留事件，收件记录为 0。 |
| 通知失败 | 在 `inbox_items` 插入后触发数据库异常，HTTP 返回 503。候选仍开放，决定、批准审计、回执、事件、收件记录均为 0。撤去故障后原键重试并重放，只有 1 条批准记录和 1 条未读消息。 |
| 公开理由 | 3 号帖沿 `approval_id` 读取原批准理由，5 号帖缺少可靠批准记录时省略 `featureReason`。不对外返回恢复意见。 |

## 复测与范围

Windows、Python 3.13.7、PostgreSQL 18.7、Node 24.18.0。按[后端说明](../../../../backend/README.md)设置指向独立 PostgreSQL 18 测试库的 `TEST_DATABASE_URL`，库名以 `_test` 结尾，从仓库根目录执行。

```sh
python -m pytest -q backend/tests/curation/test_features.py
python -m pytest -q backend/tests
cd frontend
npm ci
npm test
npm run test:community
npm run build
```

后端全量 343 项通过，包含 13 项精选专项。前端全量 102 项通过，包含消息中心 8 项。另跑社区专项 28 项和生产构建均通过。前端使用组件模拟数据，未做真人浏览器验收。

[#143](https://github.com/laiduo12345/SECourseDesign/issues/143) 负责发布榜单、个人过滤和降权复核。本次批准只形成入选资格和时间，未写入展示位置。按[状态图](../../../../models/state-featured.mmd)区分入选和实际上榜。[#144](https://github.com/laiduo12345/SECourseDesign/issues/144) 负责版务入口，[#148](https://github.com/laiduo12345/SECourseDesign/issues/148) 负责审核页面和批准理由公开提示。完整 AT-03 与 [#18](https://github.com/laiduo12345/SECourseDesign/issues/18) 仍需联调。

现有裁定契约仅提供帖号、动作和理由，服务端在锁内处理当前开放候选。同键重放可识别旧决定。若上一轮页面在新一轮开放后首次用新键提交，服务端无法识别页面所见的候选轮次。审核页收到状态冲突后应刷新队列并重新核对。
