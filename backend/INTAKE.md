# I1-17 外链推荐与回执

[需求 #78](https://github.com/laiduo12345/SECourseDesign/issues/78) · [推荐接口](../api/reference/02-community.md#op-recommend) · [进度接口](../api/reference/02-community.md#op-receipt) · [归并和审核设计](../docs/detail/intake.md)

## 成员提交

使用同源会话、`X-CSRF-Token` 和 `Idempotency-Key` 调用 `POST /api/v1/recommendations`。成员需注册满 168 小时，且没有生效的限流、禁言或封禁。

1. 直接推荐时填写 `title`、`originalUrl`、`source`、`boardId`、`reason`，可附原文 `summary`。省略 `draftId` 和 `X-Draft-Version`。
2. 从外链草稿发起时先保存，提交同样的五项原值和 `draftId`，在 `X-Draft-Version` 中传入保存结果的 `version`。缺少版本返回 `422`，旧版本或字段不同返回 `409`。摘要仅随本次推荐提交，保留已有草稿的 Markdown 和标签。审核快照中不含私稿正文。
3. 超时重试沿用相同的键、版本和输入。更换内容或版本须用新键。重试与 `GET /api/v1/receipts/{receiptId}` 均读取当前进度，只有提交者或管理员可查。原帖隐藏、下架或删除后，回执省略 `postId`，原地址仍指向同一资源。
4. 若写入成功但响应丢失，可以从 `GET /api/v1/receipts` 找回本人回执。按编号倒序分页，可传 `draftId` 只看一份稿件的记录。列表只取提交时的标题、稿号、回执编号与当前状态，管理员也只列出本人的推荐。打开详情时重新校验原帖可见性。

三种成功结果均返回 HTTP 200。以下是独立测试库中的示例。

| 回执 | 处理结果 |
| --- | --- |
| `{"receiptId":"1","outcome":"published","postId":"1"}` | 公开新帖，有稿时沿用稿号。成员只记一次发帖流水。 |
| `{"receiptId":"2","outcome":"linked","postId":"1"}` | 主地址或别名命中，保留本人私稿。 |
| `{"receiptId":"3","outcome":"pending","candidateId":"1"}` | 命中相似原文或已有待审地址。相同规范地址共用候选，送审草稿版本递增并暂停编辑。 |

## #73 查重模块接入

[正式入口](app/main.py) 通过 `create_app(settings, intake_policy=UrlDedupPolicy())` 启用[原文查重](DEDUP.md)。单独调用应用工厂而未传入 [DedupPolicy](app/intake/policy.py) 时，需要查重的新推荐返回 `503 DEDUP_UNAVAILABLE`，不创建地址、候选、原文或回执。已成功的推荐仍可重试和查询。

成员推荐与种子行都要求带主机名的绝对 HTTP(S) 地址。去掉锚点与 `utm_*` 后，规范地址最多 2600 个 UTF-8 字节，为 PostgreSQL 默认 8 KiB 页的唯一索引预留开销。地址格式错误或超长时返回 `422 INVALID_INPUT`，不截断业务参数。成功输入保留原始地址。

| 方法 | 约定 |
| --- | --- |
| `normalize(raw_url)` | 离线规范化，原始输入另存。 |
| `lookup(db, normalized_url)` | 命中时返回地址表的 `resource_addresses.id`，主地址和别名均可。未命中返回 `None`。接收事务在冲突后锁定并重读地址的实际归属。 |
| `matches(db, title, summary)` | 用传入的连接查询当前原文。只返回达到阈值的 `Match(resource_id, intersection, union)`，每个资源一条，分母为正，单字符相等可表示为 1/1。无匹配返回空列表。不可用时抛出异常，禁止将查重失败当作无匹配。 |

接收事务使用 PostgreSQL `READ COMMITTED`。同一成员或同一种子批次的请求先锁定所属记录。地址锁保护同地址的归属及待审候选。全新地址还需获取事务级锁 `pg_advisory_xact_lock(78, 1)`，在下一条语句重新查询匹配项，直至发布或送审完成。这样两个不同地址可看到先提交的相似原文。代价是新地址的最终比较阶段串行执行。适配器不得另开连接、联网或自行提交。

## #79 种子和审核接入

实现、接口示例和复测结果见 [SEED-REVIEW.md](SEED-REVIEW.md)。

批次接口负责管理员授权、保存 `seed_imports.operator_id` 与遴选理由、重试复用批次编号。每行在独立事务内调用 [accept_input](app/intake/service.py)，失败时回滚本行。

```python
from backend.app import intake

with engine.begin() as db:
    item = intake.SeedItem(
        title=row["title"], originalUrl=row["originalUrl"],
        source=row["source"], boardId=row["boardId"],
    )
    result = intake.accept_input(
        db, row["rowKey"], item, seed_id=batch_id, policy=app.state.intake_policy,
    )
    receipt = result.model_dump(exclude_none=True)
```

种子输入按 `(seed_id, input_key)` 去重。管理员作为导入操作者留痕，种子公开帖的 `author_id` 为空，不记管理员的个人发帖流水。成员输入按 `(member_id, input_key)` 去重。每条 `intake_records` 保存原始链接、提交快照和首次结果。

裁定事务需更新相关回执的 `outcome` 和 `resource_id`，保留 `initial_outcome`。退回理由来自 `intake_decisions.reason`。审核时通过 `candidate_drafts` 找到所有送审稿，只允许发起稿成帖，其余稿件恢复私有时同步推进草稿版本。新增原文的裁定需与接收事务协调地址锁和相似性检查。

## 验证范围

按[后端测试说明](README.md)配置独立 PostgreSQL 18 测试库，执行 `python -m pytest -q backend/tests/intake`。并发用例让两名成员先同时查不到地址再竞争写入，断言一条地址、一份原文、一个公开帖、两份输入及回执、一条发帖流水。另测同键竞争、跨地址相似、等待期间退出、种子与成员竞争和审计失败回滚。

测试使用 #73 的实际规范化、查找和相似度判定。正式入口测试覆盖等价地址、重放和 4/5、4/6 两侧的结果。#79 已接通实际种子批次、候选列表和 `link`/`approve`/`return` 单项裁定，测试见 [test_seed_review.py](tests/intake/test_seed_review.py)；采集候选的补全元数据和批量裁定留到 I2，最新/板块/详情页可见性由 #68 的接口测试覆盖。
