# ER-01　社区、身份与问答

[CL-01](../../models/class-community.mmd) · UC-01～07、19、22 · SQ-05、07、09、10 · ST-01、05

草稿、公开帖及治理后的帖子共用同一主键。公开入口只查 `publication_state = 'public'`，锁定只限制新增回复。作者的私有草稿与送审快照分开授权。外链稿件发布时写入对应原文与版本，未通过的草稿不占原文唯一键。

**写入边界。** 登录后仅保存令牌摘要。会话撤销、过期、操作人归属和板块管辖都在服务端检查。常规发帖前锁定成员，按服务器时间统计最近十分钟内成功的发帖和回复。新号或限流账号最多三次，恰好十分钟前的动作退出统计。保存草稿、请求重放和被拒操作不占额度。禁言、封禁期间拒绝写入。

**采纳。** 按问题行加锁并核对提问者、帖子类型与答案归属。相同请求键和目标复用首次结果，键相同但目标不同返回冲突。选择已采纳答案只存回执。改选先结束旧记录再追加一条，同时写入操作回执和新答主的通知。按问题与答案序号的组合外键拒绝跨题采纳。

**规范化。** 标签、角色及关注目标均用关联表，避免把多值列表塞进成员或帖子。订阅源的关注关系列在 ER-02。板块名只在板块表维护。内容查询是应用读取逻辑，信任级别按注册时间、有效处置和贡献现场计算。

## 主要关系

![核心实体与关系](../../models/design/er-community.svg)

[Mermaid 源文件](../../models/design/er-community.mmd) · 图中只展开核心字段，跨图同名表指向同一实体。

## 字段字典

主键和标有 NOT NULL 的列必填，其余允许空值。IDENTITY 由数据库分配，时间统一采用带时区时间戳。表后列出组合约束及附加索引。

### members · 成员账号

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 账号主键 |
| `login` | `text NOT NULL UNIQUE CHECK (btrim(login) <> '')` | 规范化登录名 |
| `password_hash` | `text NOT NULL` | 带盐口令散列 |
| `registered_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 注册时间 |

### profiles · 个人资料

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint PRIMARY KEY REFERENCES members` | 成员 |
| `nickname` | `text NOT NULL` | 昵称 |
| `avatar_url` | `text` | 头像地址 |
| `bio` | `text` | 个人简介 |
| `tech_stack` | `text` | 自由填写的技术栈简介 |

### sessions · 登录会话

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 会话主键 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 成员 |
| `token_hash` | `text NOT NULL UNIQUE` | 随机令牌摘要 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 创建时刻 |
| `expires_at` | `timestamptz NOT NULL` | 失效期限 |
| `revoked_at` | `timestamptz` | 主动撤销时刻 |

- `CHECK (expires_at > created_at)`

### roles · 全站角色

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `code` | `text PRIMARY KEY CHECK (code IN ('member','moderator','admin'))` | 角色代码 |
| `name` | `text NOT NULL UNIQUE` | 角色显示名 |

### member_roles · 角色分配

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 成员 |
| `role_code` | `text NOT NULL REFERENCES roles` | 角色 |

- `PRIMARY KEY (member_id, role_code)`

### boards · 技术板块

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 板块主键 |
| `name` | `text NOT NULL UNIQUE` | 板块名称 |

### board_grants · 版主管辖

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 持有版主角色的成员 |
| `board_id` | `bigint NOT NULL REFERENCES boards` | 获授权的板块 |

- `PRIMARY KEY (member_id, board_id)`

### account_restrictions · 账号处置历史

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 处置主键 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 被处置成员 |
| `operator_id` | `bigint NOT NULL REFERENCES members` | 管理员 |
| `action` | `text NOT NULL CHECK (action IN ('throttle','mute','ban'))` | 限流、禁言或封禁 |
| `reason` | `text NOT NULL` | 处置理由 |
| `starts_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 起始时刻 |
| `ends_at` | `timestamptz` | 截止时刻，空表示长期 |

- `CHECK (ends_at > starts_at)`
- `CREATE INDEX ix_restriction_member ON account_restrictions (member_id, starts_at)`

### posts · 帖子和草稿

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 帖子主键 |
| `author_id` | `bigint REFERENCES members` | 站内作者，采集或种子可为空 |
| `board_id` | `bigint REFERENCES boards` | 未完成的草稿可以暂缺板块 |
| `kind` | `text NOT NULL CHECK (kind IN ('article','discussion','question','external'))` | 帖子类别 |
| `title` | `text` | 标题 |
| `body_markdown` | `text` | 正文或可展示的摘要 |
| `publication_state` | `text NOT NULL DEFAULT 'draft' CHECK (publication_state IN ('draft','pending','public','hidden','withdrawn','deleted'))` | 发布状态 |
| `feature_state` | `text NOT NULL DEFAULT 'normal' CHECK (feature_state IN ('normal','candidate','featured','downranked'))` | 推荐状态 |
| `locked` | `boolean NOT NULL DEFAULT false` | 是否锁定回复 |
| `pinned` | `boolean NOT NULL DEFAULT false` | 是否置顶 |
| `resource_id` | `bigint UNIQUE` | 绑定的原文，草稿不占用原文 |
| `public_revision` | `integer` | 公开采用的原文版本号 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 初次保存 |
| `published_at` | `timestamptz` | 首次公开时刻 |
| `updated_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 最近内容更新时间 |
| `draft_version` | `integer NOT NULL DEFAULT 1 CHECK (draft_version > 0)` | 本人草稿的乐观锁版本，替换时递增，独立于公开原文版本 |
| `post_version` | `integer NOT NULL DEFAULT 1 CHECK (post_version > 0)` | 已发布帖子的乐观锁版本，作者修订和删除时递增，独立于草稿及外链原文版本 |

- `CHECK (author_id IS NOT NULL OR (kind = 'external' AND resource_id IS NOT NULL))`
- `CHECK (publication_state NOT IN ('draft','pending') OR author_id IS NOT NULL)`
- `CHECK (publication_state NOT IN ('public','hidden','withdrawn') OR (board_id IS NOT NULL AND NULLIF(btrim(title),'') IS NOT NULL AND published_at IS NOT NULL AND (kind <> 'external' OR resource_id IS NOT NULL)))`
- `CHECK ((resource_id IS NULL) = (public_revision IS NULL))`
- `CHECK (resource_id IS NULL OR (kind = 'external' AND publication_state NOT IN ('draft','pending')))`
- `CHECK (publication_state = 'public' OR (NOT pinned AND feature_state = 'normal'))`
- `CREATE INDEX ix_latest ON posts (published_at DESC, id DESC) WHERE publication_state = 'public'`
- `CREATE INDEX ix_board_latest ON posts (board_id, published_at DESC, id DESC) WHERE publication_state = 'public'`
- `CREATE INDEX ix_author_drafts ON posts (author_id, updated_at DESC, id DESC) WHERE publication_state IN ('draft','pending')`

### external_drafts · 外链投稿编辑信息

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `post_id` | `bigint PRIMARY KEY REFERENCES posts` | 稿件 |
| `original_url` | `text` | 填写的原始链接 |
| `source_name` | `text` | 来源名称 |
| `reason` | `text` | 推荐理由 |

### tags · 标签

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 标签主键 |
| `name` | `text NOT NULL UNIQUE` | 标签名 |

### post_tags · 帖子标签

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 帖子 |
| `tag_id` | `bigint NOT NULL REFERENCES tags` | 标签 |

- `PRIMARY KEY (post_id, tag_id)`
- `CREATE INDEX ix_tag_posts ON post_tags (tag_id, post_id)`

### comments · 评论与分层回复

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 评论主键 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 所属帖子 |
| `parent_id` | `bigint` | 同帖父评论，顶层为空 |
| `author_id` | `bigint NOT NULL REFERENCES members` | 作者 |
| `body` | `text NOT NULL` | 评论正文 |
| `hidden` | `boolean NOT NULL DEFAULT false` | 是否独立隐藏 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 回复时间 |

- `UNIQUE (post_id, id)`
- `FOREIGN KEY (post_id, parent_id) REFERENCES comments (post_id, id)`
- `CHECK (parent_id IS NULL OR parent_id < id)`

### answers · 技术问答的答案

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `question_id` | `bigint NOT NULL REFERENCES posts` | 问题帖 |
| `answer_no` | `integer NOT NULL CHECK (answer_no > 0)` | 题内答案序号 |
| `author_id` | `bigint NOT NULL REFERENCES members` | 答主 |
| `body` | `text NOT NULL` | 答案正文 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 作答时间 |

- `PRIMARY KEY (question_id, answer_no)`

### adoptions · 采纳历史

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 采纳记录号 |
| `question_id` | `bigint NOT NULL REFERENCES posts` | 问题帖 |
| `answer_no` | `integer NOT NULL` | 该题内答案 |
| `chosen_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 采纳时间 |
| `ended_at` | `timestamptz` | 改选时关闭旧记录 |

- `FOREIGN KEY (question_id, answer_no) REFERENCES answers`
- `CHECK (ended_at >= chosen_at)`
- `UNIQUE (question_id, answer_no, id)`
- `CREATE UNIQUE INDEX uq_active_adoption ON adoptions (question_id) WHERE ended_at IS NULL`

### adoption_requests · 采纳操作回执

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `question_id` | `bigint NOT NULL REFERENCES posts` | 问题帖 |
| `request_key` | `text NOT NULL` | 题内请求键 |
| `answer_no` | `integer NOT NULL` | 目标答案 |
| `adoption_id` | `bigint NOT NULL` | 当时生效的采纳记录 |
| `changed` | `boolean NOT NULL` | 当时是否真正发生改选 |

- `PRIMARY KEY (question_id, request_key)`
- `FOREIGN KEY (question_id, answer_no, adoption_id) REFERENCES adoptions (question_id, answer_no, id)`

### publication_actions · 配额窗口中的成功动作

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `id` | `bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY` | 成功动作序号 |
| `member_id` | `bigint NOT NULL REFERENCES members` | 发起人 |
| `action_key` | `text NOT NULL` | 发帖或回复操作标识 |
| `kind` | `text NOT NULL CHECK (kind IN ('post','comment','answer'))` | 动作类型 |
| `body_hash` | `text NOT NULL` | 规范化内容指纹 |
| `occurred_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 成功时刻 |

- `UNIQUE (member_id, action_key)`
- `CREATE INDEX ix_quota ON publication_actions (member_id, occurred_at)`

### bookmarks · 收藏

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 收藏人 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 帖子 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 收藏时间 |

- `PRIMARY KEY (member_id, post_id)`

### browsing_history · 最近访问

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 访问者 |
| `post_id` | `bigint NOT NULL REFERENCES posts` | 帖子 |
| `last_seen_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 最近成功访问时间 |

- `PRIMARY KEY (member_id, post_id)`

### follow_authors · 关注作者

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 订阅者 |
| `author_id` | `bigint NOT NULL REFERENCES members` | 作者 |

- `PRIMARY KEY (member_id, author_id)`

### follow_tags · 关注标签

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 订阅者 |
| `tag_id` | `bigint NOT NULL REFERENCES tags` | 标签 |

- `PRIMARY KEY (member_id, tag_id)`

### request_receipts · 业务写请求去重

| 字段 | 类型、缺省值与约束 | 含义 |
| --- | --- | --- |
| `member_id` | `bigint NOT NULL REFERENCES members` | 当前操作者 |
| `operation` | `text NOT NULL` | 操作标识 |
| `target_key` | `text NOT NULL` | 目标资源或集合 |
| `request_key` | `text NOT NULL` | 请求键 |
| `payload_hash` | `text NOT NULL` | 请求摘要 |
| `result_ref` | `text NOT NULL` | 首次回执或结果标识，禁止保存私有正文 |
| `created_at` | `timestamptz NOT NULL DEFAULT clock_timestamp()` | 首次成功时间 |

- `PRIMARY KEY (member_id, operation, target_key, request_key)`
