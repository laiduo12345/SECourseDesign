# ER-02　外链、采集与候选审核

[CL-02](../../models/class-intake.mmd) · UC-05、08～10、21、23、24 · SQ-01、02 · ST-02

成员、种子、采集每次输入分别留一条回执。原始输入随时可追溯，主地址和别名共用一个规范地址空间。写入规范地址或在冲突后锁住已有行，再判断是否关联原文、复用待审候选或直发。地址匹配优先于相似判断。

**审核。** 未知地址按输入标识复用，补齐后如命中待审项则转挂回执和稿件。可信源也必须将相似度达到 0.80 的条目转人工。阈值用片段交并集的整数比判定，显示值不参与临界判断。通过前锁定候选，复查链接和建候选的来源。只允许一份有效审核决定。确认重复写入别名并保留原帖。确认独立时只发布发起稿或新建一帖，其他送审稿退回私有。退回、关联、通过均同步更新关联回执。

**采集与恢复。** 网络读取在事务外，解析完成后先固化批次条目。逐条事务写入结果与相应原文、版本、帖子及审计。中断后按批次清单补缺项。汇总按首次处理结果重算，审核进度只改变当前回执。超时自动重试最多三次，单源失败不阻断其他来源。重跑使用原任务号。

**规范化。** 地址和版本分别依赖原文身份，原文版本由资源与版本号确定。帖子通过组合外键指向实际公开的版本。每条原文一个主地址由创建事务和条件唯一索引共同保证。输入快照保留当时的事实，查询和去重使用结构化外键。

## 主要关系

![核心实体与关系](../../models/design/er-intake.svg)

[Mermaid 源文件](../../models/design/er-intake.mmd) · 图中只展开核心字段，跨图同名表指向同一实体。

## 字段字典

主键和标有 NOT NULL 的列必填，其余允许空值。IDENTITY 由数据库分配，时间统一采用带时区时间戳。表后列出组合约束及附加索引。

### sources · 可信内容源

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 来源主键 |
| `feed_url` | `text NOT NULL UNIQUE` | 订阅地址 |
| `name` | `text NOT NULL` | 来源名称 |
| `protocol` | `text NOT NULL CHECK (protocol IN ('rss','atom'))` | 协议 |
| `domain` | `text NOT NULL` | 技术领域 |
| `reputation` | `integer NOT NULL DEFAULT 0 CHECK (reputation BETWEEN 0 AND 100)` | 来源信誉，自动发布至少 80 分 |
| `enabled` | `boolean NOT NULL DEFAULT true` | 是否启用 |
| `policy` | `text NOT NULL DEFAULT 'review' CHECK (policy IN ('review','auto'))` | 新源默认人审 |
| `interval_minutes` | `integer NOT NULL CHECK (interval_minutes > 0)` | 采集周期 |
| `next_run_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 下次计划时间 |
| `default_board_id` | `bigint REFERENCES boards` | 默认板块，空值时新文章转人工审核 |

### source_suggestions · 成员建议来源

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 建议主键 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 建议人 |
| `url` | `text NOT NULL` | 来源地址 |
| `reason` | `text NOT NULL` | 建议理由 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 提交时间 |

### follow_sources · 关注来源

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 订阅者 |
| `source_id` | `bigint NOT NULL REFERENCES sources` | 订阅源 |

- `PRIMARY KEY (member_id, source_id)`

### harvest_runs · 逐源采集任务

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 任务号 |
| `source_id` | `bigint NOT NULL REFERENCES sources` | 采集源 |
| `batch_key` | `text NOT NULL` | 同轮批次标识 |
| `status` | `text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed'))` | 运行状态 |
| `retry_count` | `integer NOT NULL DEFAULT 0 CHECK (retry_count BETWEEN 0 AND 3)` | 本轮自动重试次数 |
| `failure` | `text` | 最后失败原因 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 建立时间 |
| `lease_until` | `timestamptz` | 工作进程租约到期 |
| `finished_at` | `timestamptz` | 完成或失败时间 |

- `UNIQUE (source_id, batch_key)`

### harvest_items · 批次条目快照

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `run_id` | `bigint NOT NULL REFERENCES harvest_runs` | 所属任务 |
| `input_key` | `text NOT NULL` | 来源内稳定条目标识 |
| `snapshot` | `jsonb NOT NULL` | 拉取时的元数据快照 |

- `PRIMARY KEY (run_id, input_key)`

### seed_imports · 种子批次

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 批次主键 |
| `operator_id` | `bigint NOT NULL REFERENCES members` | 导入管理员 |
| `reason` | `text NOT NULL` | 团队遴选理由 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 导入时间 |

### resources · 原文身份

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 与站内帖子独立的原文标识 |
| `source_id` | `bigint REFERENCES sources` | 首次采集来源，成员投稿可空 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 首次录入时间 |
| `approved_source` | `text` | 审核确认的公开来源名称，来源身份仍由 source_id 确定 |

### resource_addresses · 原文主地址和别名

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 地址主键 |
| `normalized_url` | `text NOT NULL UNIQUE` | 全局规范地址 |
| `resource_id` | `bigint REFERENCES resources` | 归属，未裁定时可空 |
| `address_role` | `text NOT NULL DEFAULT 'unassigned' CHECK (address_role IN ('primary','alias','unassigned'))` | 主地址、确认别名或未分配 |

- `CHECK ((resource_id IS NULL) = (address_role = 'unassigned'))`
- `CREATE UNIQUE INDEX uq_primary_url ON resource_addresses (resource_id) WHERE address_role = 'primary'`

### resource_versions · 原文版本

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `resource_id` | `bigint NOT NULL REFERENCES resources` | 原文 |
| `revision` | `integer NOT NULL CHECK (revision > 0)` | 资源内版本号 |
| `fingerprint` | `text NOT NULL` | 元数据指纹 |
| `title` | `text NOT NULL` | 该版本标题 |
| `summary` | `text` | 可引用摘要 |
| `author_name` | `text` | 原作者署名，未知留空 |
| `published_at` | `timestamptz` | 原文发布时间 |

- `PRIMARY KEY (resource_id, revision)`
- `UNIQUE (resource_id, fingerprint)`
- `ALTER TABLE posts ADD CONSTRAINT fk_public_version FOREIGN KEY (resource_id, public_revision) REFERENCES resource_versions (resource_id, revision) MATCH FULL`

### candidates · 待发布候选

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 候选主键 |
| `address_id` | `bigint REFERENCES resource_addresses` | 缺链接时可空 |
| `origin_source_id` | `bigint REFERENCES sources` | 初建候选的采集源 |
| `origin_draft_id` | `bigint REFERENCES posts` | 发起投稿草稿 |
| `title` | `text` | 送审标题 |
| `summary` | `text` | 送审摘要 |
| `review_reason` | `text NOT NULL` | 送审理由 |
| `status` | `text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','linked','published','returned','merged'))` | 审核状态 |
| `merged_into` | `bigint REFERENCES candidates` | 并入的候选 |
| `resolved_resource_id` | `bigint REFERENCES resources` | 审核确定的原文 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 首次送审 |
| `review_version` | `integer NOT NULL DEFAULT 1 CHECK (review_version > 0)` | 候选版本，输入、匹配依据、资料或状态改变时递增 |
| `review_board_id` | `bigint REFERENCES boards` | 管理员核实的发布板块 |
| `review_source` | `text` | 管理员填写的来源名称 |
| `attribution` | `text` | 管理员核对的署名或引用说明 |

- `CHECK ((status = 'merged') = (merged_into IS NOT NULL))`
- `CHECK (id <> merged_into)`
- `CHECK ((status IN ('published','linked')) = (resolved_resource_id IS NOT NULL))`
- `CHECK (status NOT IN ('published','linked') OR address_id IS NOT NULL)`
- `CREATE UNIQUE INDEX uq_pending_address ON candidates (address_id) WHERE status = 'pending' AND address_id IS NOT NULL`

### candidate_drafts · 当前送审稿归属

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `draft_id` | `bigint PRIMARY KEY REFERENCES posts` | 送审草稿 |
| `candidate_id` | `bigint NOT NULL REFERENCES candidates` | 正在处理的候选 |

### candidate_matches · 相似原文

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `candidate_id` | `bigint NOT NULL REFERENCES candidates` | 候选 |
| `resource_id` | `bigint NOT NULL REFERENCES resources` | 被比较的原文 |
| `similarity` | `numeric(8,7) NOT NULL CHECK (similarity BETWEEN 0 AND 1)` | 片段集合相似度展示值 |
| `matched_revision` | `integer` | 计算该分数时命中的原文版本。升级前的历史匹配保留空值 |

- `PRIMARY KEY (candidate_id, resource_id)`
- `FOREIGN KEY (resource_id, matched_revision) REFERENCES resource_versions (resource_id, revision)`

### intake_records · 每次输入及回执

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 处理回执号 |
| `member_id` | `bigint REFERENCES members` | 成员投稿人 |
| `seed_id` | `bigint REFERENCES seed_imports` | 种子导入批次 |
| `run_id` | `bigint REFERENCES harvest_runs` | 采集任务 |
| `input_key` | `text NOT NULL` | 对应请求、导入行或批次条目标识 |
| `draft_id` | `bigint REFERENCES posts` | 关联的私有稿件 |
| `original_url` | `text` | 未规范化原始链接 |
| `submitted_data` | `jsonb NOT NULL` | 输入快照，含标题、来源、板块、推荐或遴选理由 |
| `address_id` | `bigint REFERENCES resource_addresses` | 规范地址 |
| `candidate_id` | `bigint REFERENCES candidates` | 关联候选 |
| `resource_id` | `bigint REFERENCES resources` | 结果原文 |
| `initial_outcome` | `text NOT NULL CHECK (initial_outcome IN ('published','linked','pending','failed'))` | 首次处理结果，统计按此重算 |
| `outcome` | `text NOT NULL CHECK (outcome IN ('published','linked','pending','returned','failed'))` | 当前回执 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 首次提交时间 |
| `original_candidate_id` | `bigint REFERENCES candidates` | 合并前首次关联的候选，未转挂时为空 |

- `CHECK (num_nonnulls(member_id, seed_id, run_id) = 1)`
- `CHECK (draft_id IS NULL OR member_id IS NOT NULL)`
- `CHECK (outcome <> 'pending' OR candidate_id IS NOT NULL)`
- `CHECK (outcome NOT IN ('published','linked') OR resource_id IS NOT NULL)`
- `FOREIGN KEY (run_id, input_key) REFERENCES harvest_items`
- `UNIQUE (member_id, input_key)`
- `UNIQUE (run_id, input_key)`
- `UNIQUE (seed_id, input_key)`

### intake_decisions · 人工审核决定

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `candidate_id` | `bigint PRIMARY KEY REFERENCES candidates` | 每个候选仅首次裁定有效 |
| `reviewer_id` | `bigint NOT NULL REFERENCES members` | 管理员 |
| `outcome` | `text NOT NULL CHECK (outcome IN ('approve','return','link'))` | 通过、退回或确认重复 |
| `reason` | `text NOT NULL CHECK (btrim(reason) <> '')` | 决定理由 |
| `decided_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 决定时刻 |
