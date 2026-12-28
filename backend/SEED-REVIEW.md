# I1-18 种子批量导入和成员推荐单项复核 · #79

实现入口：[review.py](app/intake/review.py)；请求/响应模型：[models.py](app/intake/models.py)；路由：[routes.py](app/intake/routes.py)。共用接收事务见 [service.py](app/intake/service.py)。本任务实现 [OpenAPI](../api/openapi.yaml) 中的 `seeds`、`candidates`、`decideIntake`；采集候选的补全元数据 `completeCandidate` 与批量裁定 `batchDecide` 按计划留到 I2。

## `POST /api/v1/seed-imports`

- 仅管理员；需要登录 Cookie、`X-CSRF-Token` 和 `Idempotency-Key`。
- 请求体：`{"reason":"团队遴选理由","items":[{"rowKey":"row-1","originalUrl":"https://…","title":"…","source":"…","boardId":"1"}]}`；`rowKey` 批内唯一，整批 `items` 至少一行。
- 创建批次前校验所有行的板块、地址和行标识。规范地址与原始 `rowKey` 各最多 2600 个 UTF-8 字节。超长返回 422，不创建批次或回执。通过后创建或复用 `seed_imports`，逐行在独立事务中调用 `accept_input` 并保留批次理由。
- 绑定批次与逐行提交时复验管理员角色、会话和账号限制。排队期间退出返回 401，封禁或禁言返回 403。当前行回滚，已提交行保留。恢复权限后可用原键和原请求继续。
- 同一管理员用同一 `Idempotency-Key` 重放同一请求，取回原批次，逐行返回原回执，不新增 `seed_imports`、`intake_records`、原文、公开帖或审计；同键换内容返回 `409 IDEMPOTENCY_CONFLICT`。
- 新地址按 #73/#78 的统一路径分流：无匹配直接常规发布（种子公开帖 `author_id` 为空），命中相似原文则进入待审候选；已在同地址/候选上的输入挂到原记录。
- 返回 `BatchResult.receipts`，顺序与 `items` 一致。逐行事务的失败只回滚该行；用同一请求键重试会复用批次并跳过已成功的行。

## `GET /api/v1/candidates`

仅管理员（普通成员 `403 FORBIDDEN`）。无缓存。查询参数：

| 参数 | 含义 |
| --- | --- |
| `sourceId` | 按候选首次采集源过滤，I1 种子/推荐候选通常为空 |
| `status` | `pending`、`published`、`linked`、`returned`、`merged`；常用 `status=pending` |
| `q` | 在候选快照标题、摘要中匹配字面子串，忽略大小写。`%`、`_` 和反斜杠按普通字符处理 |
| `cursor` / `limit` | 按候选编号倒序分页，`limit` 1～100，默认 20 |

每个条目返回候选快照 `title/summary`、最早输入保留的 `originalUrl`、`boardId` 与 `submittedReason`、`review_reason`（`reason`）、`matches`（资源编号、当前版本标题、相似度 0～1）、全部 `receiptIds`、`mergedInto` 和当前 `status`。只向管理员展示送审快照；不返回成员私稿正文。

## `POST /api/v1/candidates/{candidateId}/decision`

仅管理员；需要 CSRF 与 `Idempotency-Key`。请求体：

```json
{"action":"link","resourceId":"1","reason":"确认重复原文"}
{"action":"approve","reason":"核实为独立原文"}
{"action":"return","reason":"缺少可核验署名"}
```

所有动作必须有非空理由。审核人、送审稿作者和首位提交者统一按成员编号升序加锁，再锁送审稿、地址和候选。锁后复验会话、权限、稿件归属及候选状态。首个有效决定生效，`intake_decisions` 每个候选只有一行。

通过前与新输入共用事务锁 `pg_advisory_xact_lock(78, 1)`，重新查重并持锁到提交。若出现新的相似原文，只补充候选的匹配依据，返回 409，管理员刷新后重新裁定。查重不可用时返回 503。成员推荐还会复查实际发布作者的外链资格，资格变化时返回 409。上述情况均保持待审，不新增决定或公开帖，仍可关联或退回。

| 动作 | 回执/状态 | 地址与原文 | 公开帖 | 送审稿 |
| --- | --- | --- | --- | --- |
| `link` | 所有关联回执 `outcome=linked`；候选 `status=linked`、`resolved_resource_id=目标原文` | 候选地址成为目标原文的 `alias`；不新增原文/版本 | 不新增；原帖可读时回执带 `postId` | 全部恢复私有 `draft`，版本 +1，解除候选归属 |
| `approve` | 所有关联回执 `outcome=published`；候选 `status=published`、`resolved_resource_id=新原文` | 建立唯一新原文及版本 1，候选地址成为 `primary`；无链接/标题/板块不能通过 | 只发布一篇：有发起稿就发布发起稿，否则新建一个公开帖 | 发起稿转 `public`；其他送审稿全部回私有并版本 +1；解除候选归属 |
| `return` | 所有关联回执 `outcome=returned` 且带退回理由；候选 `status=returned`、`resolved_resource_id=NULL` | 不改地址/原文 | 不新增 | 全部恢复私有 `draft`，版本 +1，解除候选归属 |

`approve` 无发起稿时：最早输入来自种子或采集任务（`member_id` 为空）就新建无作者种子公开帖；最早输入来自成员直接推荐时就为该成员沿用原输入新建/发布外链稿。创建的新原文、公开帖、别名、回执、决定和审计在同一事务提交。

同一个已提交决定（action、reason、link 的 resourceId 均相同）无论用原键还是新键重放，都返回原候选的主回执，不新增决定、审计或发帖；同一候选换成不同决定返回 `409 STATE_CONFLICT`。并发裁定由候选行锁串行，只有一个有效决定。每次裁定追加一条 `audit_logs`：`target_kind='candidate'`、`target_key=<候选编号>`、`operator_id=<审核人>`、`reason`、`before_data`/`after_data` 中包含候选/回执/稿件状态变化。

## 测试

```sh
python -m pytest -q backend/tests/intake/test_seed_review.py
python -m pytest -q backend/tests/intake/test_review_transactions.py
python -m pytest -q backend/tests/intake
python -m pytest -q backend/tests
```

2026-12-28，本地 PostgreSQL 18.6（`devforum_test` 独立测试库）：

- `test_seed_batch_replays_and_member_alias_links`：种子批次、同键重放、换内容 409、带锚点成员推荐关联原帖。
- `test_seed_batch_is_admin_only_and_validates_rows`：普通成员 403、重复行键 422、未知板块 404 且不落库。
- `test_candidate_queue_link_alias_and_replay`：待审队列字段快照、link 后别名/回执/草稿/审计、同决定重放、换决定 409、再次推荐别名。
- `test_candidate_approve_publishes_origin_and_restores_other_drafts`：两份送审稿时只发布发起稿，其他稿回私有，所有回执指向同一帖，审计只写一次。
- `test_candidate_approve_creates_new_seed_post_when_no_draft`：无发起稿候选通过后新建唯一无作者公开帖。
- `test_member_direct_candidate_approve_creates_authored_external_post`：成员直接推荐候选无发起稿时，通过后为原成员新建并发布唯一外链帖。
- `test_return_and_missing_link_cannot_publish`：退回回执/理由/稿件恢复，缺链接候选不能强行发布。
- `test_concurrent_decisions_leave_one_winner`：两个管理员同时 approve/return，仅一个 200、另一个 409，只留一条决定与审计。

初版新增 8 个测试，接收套件 47 项和完整后端套件 191 项通过。后续[事务回归测试](tests/intake/test_review_transactions.py)覆盖管理员封禁、排队时退出及原批次续跑、投稿人资格变化、两位作者同时裁定、查重与审核的两种提交顺序、查重故障、行标识字节边界和字面搜索。
