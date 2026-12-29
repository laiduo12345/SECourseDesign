# 外链推荐、种子导入与候选复核

[归并设计](../docs/detail/intake.md) · [成员接口](../api/reference/02-community.md#op-recommend) · [审核接口](../api/reference/03-intake.md) · [接收事务](app/intake/service.py) · [复核事务](app/intake/review.py)

## 成员提交

使用同源会话、`X-CSRF-Token` 和 `Idempotency-Key` 调用 `POST /api/v1/recommendations`。成员需注册满 168 小时，且没有生效的限流、禁言或封禁。

1. 直接推荐时填写 `title`、`originalUrl`、`source`、`boardId`、`reason`，可附原文 `summary`。省略 `draftId` 和 `X-Draft-Version`。
2. 从外链草稿发起时先保存，提交同样的五项原值和 `draftId`，在 `X-Draft-Version` 中传入保存结果的 `version`。缺少版本返回 `422`，旧版本或字段不同返回 `409`。摘要仅随本次推荐提交，保留已有草稿的 Markdown 和标签。审核快照中不含私稿正文。
3. 超时重试沿用相同的键、版本和输入。更换内容或版本须用新键。重试与 `GET /api/v1/receipts/{receiptId}` 均读取当前进度，只有提交者或管理员可查。原帖隐藏、下架或删除后，回执省略 `postId`，原地址仍指向同一资源。
4. 若写入成功但响应丢失，可以从 `GET /api/v1/receipts` 找回本人回执。按编号倒序分页，可传 `draftId` 只看一份稿件的记录。列表只取提交时的标题、稿号、回执编号与当前状态，管理员也只列出本人的推荐。打开详情时重新校验原帖可见性。

| 回执 | 处理结果 |
| --- | --- |
| `published` | 以原稿或新稿发布一个公开帖，只记一次发帖流水。 |
| `linked` | 主地址或别名命中已有原文，保留本人私稿。 |
| `pending` | 待审地址或相似原文进入候选队列。同一规范地址共用候选，送审稿版本递增并暂停编辑。 |

## 查重策略

[正式入口](app/main.py) 通过 `create_app(settings, intake_policy=UrlDedupPolicy())` 启用[原文查重](app/dedup.py)。单独调用应用工厂而未传入 [DedupPolicy](app/intake/policy.py) 时，需要查重的新推荐返回 `503 DEDUP_UNAVAILABLE`，不创建地址、候选、原文或回执。已成功的推荐仍可重试和查询。

成员推荐与种子行都要求带主机名的绝对 HTTP(S) 地址。去掉锚点与 `utm_*` 后，规范地址最多 2600 个 UTF-8 字节，为 PostgreSQL 默认 8 KiB 页的唯一索引预留开销。地址格式错误或超长时返回 `422 INVALID_INPUT`，不截断业务参数。成功输入保留原始地址。

| 方法 | 约定 |
| --- | --- |
| `normalize(raw_url)` | 离线规范化，原始输入另存。 |
| `lookup(db, normalized_url)` | 命中时返回地址表的 `resource_addresses.id`，主地址和别名均可。未命中返回 `None`。接收事务在冲突后锁定并重读地址的实际归属。 |
| `matches(db, title, summary)` | 用传入的连接取每个原文修订号最大的版本。只返回达到阈值的 `Match(resource_id, intersection, union)`，每个资源一条，分母为正，单字符相等可表示为 1/1。无匹配返回空列表。不可用时抛出异常，禁止将查重失败当作无匹配。 |

接收事务使用 PostgreSQL `READ COMMITTED`。同一成员或同一种子批次的请求先锁定所属记录。地址锁保护同地址的归属及待审候选。全新地址还需获取事务级锁 `pg_advisory_xact_lock(78, 1)`，在下一条语句重新查询匹配项，直至发布或送审完成。这样两个不同地址可看到先提交的相似原文。代价是新地址的最终比较阶段串行执行。适配器不得另开连接、联网或自行提交。

## 种子批次

管理员通过 [`POST /seed-imports`](../api/reference/03-intake.md#op-seeds) 提供遴选理由和至少一行数据。写请求使用登录会话、防伪令牌和请求键。

1. 建立批次前校验全部板块、地址及批内唯一的 `rowKey`。行键和规范地址分别不得超过 2600 个 UTF-8 字节，校验失败返回 422，不创建批次或回执。
2. 同一管理员使用同键、同内容复用批次，换内容返回 `409 IDEMPOTENCY_CONFLICT`。每行独立调用 `accept_input`，按 `(seed_id, input_key)` 去重，回执顺序与输入一致。成员推荐按 `(member_id, input_key)` 去重。
3. 绑定批次和逐行提交时复查权限。退出返回 401，禁言或封禁返回 403。只回滚失败行，恢复后按原请求重试并跳过已成功行。保留导入人及理由，种子帖无作者，不记管理员发帖流水。

## 单项复核

[候选队列](../api/reference/03-intake.md#op-candidates)仅管理员可读，不缓存。可按首次来源、状态及标题或摘要筛选，`%`、`_` 与反斜杠按字面匹配。编号倒序分页，默认 20 条，上限 100。展示输入快照、匹配依据和关联回执，不暴露私稿正文。

[裁定](../api/reference/03-intake.md#op-decideintake)要求非空理由。按成员编号升序锁定审核人、作者和首位提交者，再锁稿件、地址和候选。锁后复验会话、角色、归属与状态。

| 裁定 | 原文与稿件 | 回执 |
| --- | --- | --- |
| `link` | 地址成为既有原文的别名，全部送审稿恢复私有 | `linked`，仅在原帖可读时返回 `postId` |
| `approve` | 复查链接、标题、板块与作者资格。只发布发起稿或按最早输入新建一帖，其余送审稿恢复私有 | `published`，指向同一新原文 |
| `return` | 不改原文，全部送审稿恢复私有 | `returned`，附退回理由 |

通过前持有同一查重锁重算匹配。出现新匹配或作者失去资格时返回 409，查重不可用返回 503。保留待审状态，不创建决定或公开帖。所有恢复私有的稿件均解除候选绑定并推进版本。

原文、帖子、别名、回执、决定和审计同事务提交。回执保留 `initial_outcome`。每个候选只接受一个有效决定。动作、理由和目标原文相同的重放返回主回执，不新增审计或帖子。不同决定返回 `409 STATE_CONFLICT`。

## 验证

按[后端说明](README.md)配置独立测试库，在根目录运行 `python -m pytest -q backend/tests/dedup backend/tests/intake`。核对[并发去重](tests/intake/test_transactions.py)、[批次与裁定](tests/intake/test_seed_review.py)、[权限变化与回滚](tests/intake/test_review_transactions.py)。成员视角结果见 [US-03](../docs/testing/story-acceptance.md#us-03)。
