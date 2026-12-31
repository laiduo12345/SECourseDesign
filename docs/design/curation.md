# ER-03　评价、精选与首页展示

[CL-03](../../models/class-governance.mmd) · UC-11～13、19、21 · SQ-03、08 · ST-04、06

先检查身份与当前处置，再在同帖锁内确定受理时间和序号。同一成员、帖子至多一条未结束选择。同向重试保留首次时间，改向先结束旧票。信任与资格按投票时点留存，新号或受限号只能个人留存，禁言封禁拒绝操作。

**集中评价。** 正负方向分开，统计 (t−60 秒, t] 中仍持该方向的合资格账号，含当前人、有效票和待审票。第三人及以后只有新票待审，过窗不会自动转正。例举第 0、20、59 秒三票，结果为两票有效、一票待审。将第三票改至第 60 秒，首票仍计分但退出窗口，三票均有效。剔除票保留当前回执但不占窗口。复核按提交号，核验仍为当前且待审，撤回后的旧票不再计数。

**精选。** 三名有效正评或合资格提名、管理员遴选可入池。三个有效低评触发降权并撤榜，两者同达优先降权。复核恢复精选沿用原批准时刻。常规位按有效正评、高信誉正评、更新时间、帖子号降序。上海时区首个成功发布的榜单为首榜，存在近 24 小时获批且从未展示的合格帖时安排至少一条探索位。发布前复查可见性和资格，失败重试复用发布键。

**规范化。** 当前票由历史表中未结束的记录表示，统计从有效票计算。提名、候选、决定、位置各有独立身份。实际展示由榜单和位置决定，同一榜单同帖仅一次。

## 主要关系

![核心实体与关系](../../models/design/er-curation.svg)

[Mermaid 源文件](../../models/design/er-curation.mmd) · 图中只展开核心字段，跨图同名表指向同一实体。

## 字段字典

主键和标有 NOT NULL 的列必填，其余允许空值。IDENTITY 由数据库分配，时间统一采用带时区时间戳。表后列出组合约束及附加索引。

### vote_submissions · 每次评价提交

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 提交标识，同帖锁内分配决定接收顺序 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 评价帖子 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 评价人 |
| `direction` | `text NOT NULL CHECK (direction IN ('positive','negative'))` | 正向或低评 |
| `eligibility` | `text NOT NULL CHECK (eligibility IN ('personal','regular','trusted'))` | 提交时资格及信誉 |
| `status` | `text NOT NULL CHECK (status IN ('personal','pending','effective','excluded','inactive'))` | 当前票状态 |
| `accepted_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 服务器受理时间 |
| `ended_at` | `timestamptz` | 撤回或替换时间 |

- `CHECK ((ended_at IS NULL) = (status <> 'inactive'))`
- `CHECK (status = 'inactive' OR ((status = 'personal') = (eligibility = 'personal')))`
- `CHECK (ended_at >= accepted_at)`
- `CREATE UNIQUE INDEX uq_live_vote ON vote_submissions (post_id, member_id) WHERE ended_at IS NULL`
- `CREATE INDEX ix_window ON vote_submissions (post_id, direction, accepted_at, id) WHERE status IN ('effective','pending')`

### vote_reviews · 单票复核

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `submission_id` | `bigint PRIMARY KEY REFERENCES vote_submissions` | 首次有效复核对应的提交 |
| `reviewer_id` | `bigint NOT NULL REFERENCES members` | 复核管理员 |
| `verdict` | `text NOT NULL CHECK (verdict IN ('confirm','exclude'))` | 确认或剔除 |
| `reason` | `text NOT NULL` | 复核理由 |
| `reviewed_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 复核时间 |

### personal_filters · 个人不感兴趣

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 设置人 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 被过滤的帖子 |

- `PRIMARY KEY (member_id, post_id)`

### featured_candidates · 精选候选历史

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 候选号 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 已公开帖子 |
| `basis` | `text NOT NULL` | 入池依据 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 入池时间 |
| `closed_at` | `timestamptz` | 退出候选池时间 |

- `UNIQUE (post_id, id)`
- `CHECK (closed_at >= created_at)`
- `CREATE UNIQUE INDEX uq_open_feature ON featured_candidates (post_id) WHERE closed_at IS NULL`

### nominations · 精选提名

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `candidate_id` | `bigint NOT NULL REFERENCES featured_candidates` | 所属候选 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 提名人 |
| `reason` | `text NOT NULL` | 提名理由 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 提名时间 |

- `PRIMARY KEY (candidate_id, member_id)`

### featured_decisions · 精选与降权决定

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 决定号 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 目标帖子 |
| `candidate_id` | `bigint` | 关联的入池记录 |
| `operator_id` | `bigint REFERENCES members` | 人工决定的管理员 |
| `action` | `text NOT NULL CHECK (action IN ('approve','return','downrank','restore_featured','restore_normal','maintain_downrank'))` | 裁定动作 |
| `approval_id` | `bigint` | 恢复资格沿用的原批准记录 |
| `reason` | `text NOT NULL` | 理由 |
| `decided_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 入选或复核时刻 |

- `UNIQUE (post_id, id)`
- `FOREIGN KEY (post_id, candidate_id) REFERENCES featured_candidates (post_id, id)`
- `FOREIGN KEY (post_id, approval_id) REFERENCES featured_decisions (post_id, id)`
- `CHECK (operator_id IS NOT NULL OR action = 'downrank')`
- `CHECK (action <> 'restore_featured' OR approval_id IS NOT NULL)`

### featured_lists · 榜单发布记录

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 榜单号 |
| `publish_key` | `text NOT NULL UNIQUE` | 发布操作标识 |
| `local_day` | `date NOT NULL` | 业务日期 |
| `is_first` | `boolean NOT NULL` | 是否当天首个成功发布的榜单 |
| `published_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 发布时间 |

- `CREATE UNIQUE INDEX uq_first_list ON featured_lists (local_day) WHERE is_first`

### placements · 榜单实际位置

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `list_id` | `bigint NOT NULL REFERENCES featured_lists` | 榜单 |
| `position` | `integer NOT NULL CHECK (position > 0)` | 排序位置 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 原帖 |
| `slot` | `text NOT NULL CHECK (slot IN ('regular','explore'))` | 常规位或探索位 |
| `approval_id` | `bigint` | 发布时原帖的批准记录。升级前的历史位置可为空 |

- `FOREIGN KEY (post_id, approval_id) REFERENCES featured_decisions (post_id, id)`
- `PRIMARY KEY (list_id, position)`
- `UNIQUE (list_id, post_id)`
- `CREATE INDEX ix_placement_history ON placements (post_id, list_id)`
