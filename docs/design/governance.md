# ER-04　治理、知识库与通知

[CL-03](../../models/class-governance.mmd)、[CL-04](../../models/class-library-notifications.mmd) · UC-14～18、20～22 · SQ-04、06、07、10 · ST-03

**治理。** 举报帖子和回复只能选其一，回复从原帖确定管辖板块。跨板块移交管理员。锁案后复验授权、当前目标和案件状态。首个结案决定与目标处置、审计和通知一起提交。重复操作复用结果。复核恢复追加关联原处置的新决定。直接版务可没有案件。单独隐藏回复不改变原帖。违规隐藏或下架后恢复，原帖回到常规未置顶状态。已删除内容不可恢复。

**知识库。** 一篇原帖对应一个知识条目，跨专题共享勘误和过时标记。专题只维护条目引用与顺序，位置约束在提交时检查以便交换。专题、检索、旧链接均重查原帖可见性。隐藏保留引用，恢复后沿用原帖。来源从内容源或原文网站取得，站内稿标为站内。

**通知。** 每次真实业务动作使用稳定事件键，如 `adoption/812`。回复、采纳、结案等核心通知与业务记录同事务写入。事件和接收者组成收件主键，重试遇冲突跳过，不覆盖已读和归档时间。收件人由业务动作确定，查询强制绑定会话本人。

**规范化。** 审计快照保留当时证据，仅追加。专题内位置依赖专题与条目组合，收件状态仅依赖事件与成员组合，避免在各收件行复制事件内容。

## 主要关系

![核心实体与关系](../../models/design/er-governance.svg)

[Mermaid 源文件](../../models/design/er-governance.mmd) · 图中只展开核心字段，跨图同名表指向同一实体。

## 字段字典

主键和标有 NOT NULL 的列必填，其余允许空值。IDENTITY 由数据库分配，时间统一采用带时区时间戳。表后列出组合约束及附加索引。

### reports · 举报案件

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 案件号 |
| `reporter_id` | `bigint NOT NULL REFERENCES members` | 举报人 |
| `post_id` | `bigint REFERENCES posts` | 举报帖子 |
| `comment_id` | `bigint REFERENCES comments` | 举报回复 |
| `category` | `text NOT NULL` | 类别 |
| `description` | `text NOT NULL` | 说明 |
| `evidence` | `text NOT NULL` | 提交时证据摘要 |
| `priority` | `integer NOT NULL DEFAULT 0` | 处理优先级 |
| `status` | `text NOT NULL DEFAULT 'accepted' CHECK (status IN ('accepted','verifying','escalated','closed'))` | 案件状态 |
| `handler_id` | `bigint REFERENCES members` | 核实或接手人 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 受理时间 |

- `CHECK (num_nonnulls(post_id, comment_id) = 1)`
- `UNIQUE (id, post_id)`
- `UNIQUE (id, comment_id)`

### moderation_decisions · 内容处置与复核

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 决定号 |
| `report_id` | `bigint REFERENCES reports` | 案件，直接版务可空 |
| `prior_id` | `bigint REFERENCES moderation_decisions` | 所恢复的原决定 |
| `operator_id` | `bigint NOT NULL REFERENCES members` | 有权操作者 |
| `post_id` | `bigint REFERENCES posts` | 帖子目标 |
| `comment_id` | `bigint REFERENCES comments` | 回复目标 |
| `kind` | `text NOT NULL CHECK (kind IN ('close','direct','restore'))` | 结案、直接版务或恢复 |
| `action` | `text NOT NULL CHECK (action IN ('dismiss','hide_post','hide_comment','withdraw','delete','restore','lock','unlock','pin','unpin','nominate','feature'))` | 动作 |
| `reason` | `text NOT NULL CHECK (btrim(reason) <> '')` | 理由 |
| `decided_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 操作时间 |

- `CHECK (num_nonnulls(post_id, comment_id) = 1)`
- `CHECK (kind <> 'close' OR report_id IS NOT NULL)`
- `CHECK (kind <> 'direct' OR report_id IS NULL)`
- `CHECK ((kind = 'restore') = (prior_id IS NOT NULL))`
- `CHECK ((kind = 'restore') = (action = 'restore'))`
- `CHECK (prior_id < id)`
- `CHECK (action IN ('dismiss','restore') OR ((action = 'hide_comment') = (comment_id IS NOT NULL)))`
- `UNIQUE (id, post_id)`
- `UNIQUE (id, comment_id)`
- `FOREIGN KEY (report_id, post_id) REFERENCES reports (id, post_id)`
- `FOREIGN KEY (report_id, comment_id) REFERENCES reports (id, comment_id)`
- `FOREIGN KEY (prior_id, post_id) REFERENCES moderation_decisions (id, post_id)`
- `FOREIGN KEY (prior_id, comment_id) REFERENCES moderation_decisions (id, comment_id)`
- `CREATE UNIQUE INDEX uq_report_closure ON moderation_decisions (report_id) WHERE kind = 'close'`
- `CREATE UNIQUE INDEX uq_restore_once ON moderation_decisions (prior_id) WHERE kind = 'restore'`

### audit_logs · 追加式审计

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 审计序号 |
| `operator_id` | `bigint REFERENCES members` | 人工操作账号 |
| `task_key` | `text` | 自动任务标识 |
| `target_kind` | `text NOT NULL` | 审计对象类别 |
| `target_key` | `text NOT NULL` | 业务对象或复合键 |
| `action` | `text NOT NULL` | 动作 |
| `before_data` | `jsonb NOT NULL` | 变更前摘要 |
| `after_data` | `jsonb NOT NULL` | 变更后摘要 |
| `reason` | `text NOT NULL` | 操作依据 |
| `occurred_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 操作时间 |

- `CHECK (num_nonnulls(operator_id, task_key) = 1)`
- `CREATE INDEX ix_audit_target ON audit_logs (target_kind, target_key, occurred_at)`

### knowledge_entries · 知识条目

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `post_id` | `bigint PRIMARY KEY REFERENCES posts` | 对应的原帖 |
| `outdated` | `boolean NOT NULL DEFAULT false` | 过时标记 |
| `added_by` | `bigint NOT NULL REFERENCES members` | 收录管理员 |
| `added_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 收录时间 |

### topics · 技术专题

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 专题号 |
| `title` | `text NOT NULL` | 标题 |
| `cover_url` | `text` | 封面 |
| `intro` | `text` | 简介 |
| `editor_id` | `bigint NOT NULL REFERENCES members` | 维护人 |

### topic_entries · 专题目录

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `topic_id` | `bigint NOT NULL REFERENCES topics` | 专题 |
| `post_id` | `bigint NOT NULL REFERENCES knowledge_entries` | 知识条目的原帖 |
| `position` | `integer NOT NULL CHECK (position > 0)` | 专题内序位 |

- `PRIMARY KEY (topic_id, post_id)`
- `UNIQUE (topic_id, position) DEFERRABLE INITIALLY DEFERRED`

### corrections · 版本与勘误

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 勘误序号 |
| `post_id` | `bigint NOT NULL REFERENCES knowledge_entries` | 知识条目 |
| `applies_to` | `text NOT NULL` | 适用版本 |
| `note` | `text NOT NULL` | 勘误或说明 |
| `editor_id` | `bigint NOT NULL REFERENCES members` | 记录人 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 记录时间 |

### notification_events · 通知事件

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `event_key` | `text PRIMARY KEY` | 稳定业务动作标识 |
| `kind` | `text NOT NULL` | 事件类别 |
| `object_key` | `text NOT NULL` | 业务对象引用 |
| `occurred_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 事件时间 |

### inbox_items · 收件箱投递

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `event_key` | `text NOT NULL REFERENCES notification_events` | 通知事件 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 收件人 |
| `delivered_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 首次投递时间 |
| `read_at` | `timestamptz` | 首次已读时间 |
| `archived_at` | `timestamptz` | 归档时间 |

- `PRIMARY KEY (event_key, member_id)`
- `CREATE INDEX ix_inbox ON inbox_items (member_id, delivered_at DESC, event_key)`
