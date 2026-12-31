-- DevForum · PostgreSQL 18 · 在新建的空数据库中执行，由外层调用者提供连接。
BEGIN;
SET LOCAL search_path = public;

-- ER-01 · 成员账号
CREATE TABLE members (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    login text NOT NULL UNIQUE CHECK (btrim(login) <> ''),
    password_hash text NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-01 · 个人资料
CREATE TABLE profiles (
    member_id bigint PRIMARY KEY REFERENCES members,
    nickname text NOT NULL,
    avatar_url text,
    bio text,
    tech_stack text
);

-- ER-01 · 登录会话
CREATE TABLE sessions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint NOT NULL REFERENCES members,
    token_hash text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    CHECK (expires_at > created_at)
);

-- ER-01 · 全站角色
CREATE TABLE roles (
    code text PRIMARY KEY CHECK (code IN ('member','moderator','admin')),
    name text NOT NULL UNIQUE
);

-- ER-01 · 角色分配
CREATE TABLE member_roles (
    member_id bigint NOT NULL REFERENCES members,
    role_code text NOT NULL REFERENCES roles,
    PRIMARY KEY (member_id, role_code)
);

-- ER-01 · 技术板块
CREATE TABLE boards (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- ER-01 · 版主管辖
CREATE TABLE board_grants (
    member_id bigint NOT NULL REFERENCES members,
    board_id bigint NOT NULL REFERENCES boards,
    PRIMARY KEY (member_id, board_id)
);

-- ER-01 · 账号处置历史
CREATE TABLE account_restrictions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint NOT NULL REFERENCES members,
    operator_id bigint NOT NULL REFERENCES members,
    action text NOT NULL CHECK (action IN ('throttle','mute','ban')),
    reason text NOT NULL,
    starts_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ends_at timestamptz,
    CHECK (ends_at > starts_at)
);
CREATE INDEX ix_restriction_member ON account_restrictions (member_id, starts_at);

-- ER-01 · 帖子和草稿
CREATE TABLE posts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    author_id bigint REFERENCES members,
    board_id bigint REFERENCES boards,
    kind text NOT NULL CHECK (kind IN ('article','discussion','question','external')),
    title text,
    body_markdown text,
    publication_state text NOT NULL DEFAULT 'draft' CHECK (publication_state IN ('draft','pending','public','hidden','withdrawn','deleted')),
    feature_state text NOT NULL DEFAULT 'normal' CHECK (feature_state IN ('normal','candidate','featured','downranked')),
    locked boolean NOT NULL DEFAULT false,
    pinned boolean NOT NULL DEFAULT false,
    resource_id bigint UNIQUE,
    public_revision integer,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    published_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    draft_version integer NOT NULL DEFAULT 1 CHECK (draft_version > 0),
    post_version integer NOT NULL DEFAULT 1 CHECK (post_version > 0),
    CHECK (author_id IS NOT NULL OR (kind = 'external' AND resource_id IS NOT NULL)),
    CHECK (publication_state NOT IN ('draft','pending') OR author_id IS NOT NULL),
    CHECK (publication_state NOT IN ('public','hidden','withdrawn') OR (board_id IS NOT NULL AND NULLIF(btrim(title),'') IS NOT NULL AND published_at IS NOT NULL AND (kind <> 'external' OR resource_id IS NOT NULL))),
    CHECK ((resource_id IS NULL) = (public_revision IS NULL)),
    CHECK (resource_id IS NULL OR (kind = 'external' AND publication_state NOT IN ('draft','pending'))),
    CHECK (publication_state = 'public' OR (NOT pinned AND feature_state = 'normal'))
);
CREATE INDEX ix_latest ON posts (published_at DESC, id DESC) WHERE publication_state = 'public';
CREATE INDEX ix_board_latest ON posts (board_id, published_at DESC, id DESC) WHERE publication_state = 'public';
CREATE INDEX ix_author_drafts ON posts (author_id, updated_at DESC, id DESC) WHERE publication_state IN ('draft','pending');

-- ER-01 · 外链投稿编辑信息
CREATE TABLE external_drafts (
    post_id bigint PRIMARY KEY REFERENCES posts,
    original_url text,
    source_name text,
    reason text
);

-- ER-01 · 标签
CREATE TABLE tags (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- ER-01 · 帖子标签
CREATE TABLE post_tags (
    post_id bigint NOT NULL REFERENCES posts,
    tag_id bigint NOT NULL REFERENCES tags,
    PRIMARY KEY (post_id, tag_id)
);
CREATE INDEX ix_tag_posts ON post_tags (tag_id, post_id);

-- ER-01 · 评论与分层回复
CREATE TABLE comments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    parent_id bigint,
    author_id bigint NOT NULL REFERENCES members,
    body text NOT NULL,
    hidden boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (post_id, id),
    FOREIGN KEY (post_id, parent_id) REFERENCES comments (post_id, id),
    CHECK (parent_id IS NULL OR parent_id < id)
);

-- ER-01 · 技术问答的答案
CREATE TABLE answers (
    question_id bigint NOT NULL REFERENCES posts,
    answer_no integer NOT NULL CHECK (answer_no > 0),
    author_id bigint NOT NULL REFERENCES members,
    body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (question_id, answer_no)
);

-- ER-01 · 采纳历史
CREATE TABLE adoptions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id bigint NOT NULL REFERENCES posts,
    answer_no integer NOT NULL,
    chosen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at timestamptz,
    FOREIGN KEY (question_id, answer_no) REFERENCES answers,
    CHECK (ended_at >= chosen_at),
    UNIQUE (question_id, answer_no, id)
);
CREATE UNIQUE INDEX uq_active_adoption ON adoptions (question_id) WHERE ended_at IS NULL;

-- ER-01 · 采纳操作回执
CREATE TABLE adoption_requests (
    question_id bigint NOT NULL REFERENCES posts,
    request_key text NOT NULL,
    answer_no integer NOT NULL,
    adoption_id bigint NOT NULL,
    changed boolean NOT NULL,
    PRIMARY KEY (question_id, request_key),
    FOREIGN KEY (question_id, answer_no, adoption_id) REFERENCES adoptions (question_id, answer_no, id)
);

-- ER-01 · 配额窗口中的成功动作
CREATE TABLE publication_actions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint NOT NULL REFERENCES members,
    action_key text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('post','comment','answer')),
    body_hash text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (member_id, action_key)
);
CREATE INDEX ix_quota ON publication_actions (member_id, occurred_at);

-- ER-01 · 收藏
CREATE TABLE bookmarks (
    member_id bigint NOT NULL REFERENCES members,
    post_id bigint NOT NULL REFERENCES posts,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (member_id, post_id)
);

-- ER-01 · 最近访问
CREATE TABLE browsing_history (
    member_id bigint NOT NULL REFERENCES members,
    post_id bigint NOT NULL REFERENCES posts,
    last_seen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (member_id, post_id)
);

-- ER-01 · 关注作者
CREATE TABLE follow_authors (
    member_id bigint NOT NULL REFERENCES members,
    author_id bigint NOT NULL REFERENCES members,
    PRIMARY KEY (member_id, author_id)
);

-- ER-01 · 关注标签
CREATE TABLE follow_tags (
    member_id bigint NOT NULL REFERENCES members,
    tag_id bigint NOT NULL REFERENCES tags,
    PRIMARY KEY (member_id, tag_id)
);

-- ER-01 · 业务写请求去重
CREATE TABLE request_receipts (
    member_id bigint NOT NULL REFERENCES members,
    operation text NOT NULL,
    target_key text NOT NULL,
    request_key text NOT NULL,
    payload_hash text NOT NULL,
    result_ref text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (member_id, operation, target_key, request_key)
);

-- ER-02 · 可信内容源
CREATE TABLE sources (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    feed_url text NOT NULL UNIQUE,
    name text NOT NULL,
    protocol text NOT NULL CHECK (protocol IN ('rss','atom')),
    domain text NOT NULL,
    reputation integer NOT NULL DEFAULT 0 CHECK (reputation BETWEEN 0 AND 100),
    enabled boolean NOT NULL DEFAULT true,
    policy text NOT NULL DEFAULT 'review' CHECK (policy IN ('review','auto')),
    interval_minutes integer NOT NULL CHECK (interval_minutes > 0),
    next_run_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    default_board_id bigint REFERENCES boards
);

-- ER-02 · 成员建议来源
CREATE TABLE source_suggestions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint NOT NULL REFERENCES members,
    url text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-02 · 关注来源
CREATE TABLE follow_sources (
    member_id bigint NOT NULL REFERENCES members,
    source_id bigint NOT NULL REFERENCES sources,
    PRIMARY KEY (member_id, source_id)
);

-- ER-02 · 逐源采集任务
CREATE TABLE harvest_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL REFERENCES sources,
    batch_key text NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed')),
    retry_count integer NOT NULL DEFAULT 0 CHECK (retry_count BETWEEN 0 AND 3),
    failure text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    lease_until timestamptz,
    finished_at timestamptz,
    UNIQUE (source_id, batch_key)
);

-- ER-02 · 批次条目快照
CREATE TABLE harvest_items (
    run_id bigint NOT NULL REFERENCES harvest_runs,
    input_key text NOT NULL,
    snapshot jsonb NOT NULL,
    PRIMARY KEY (run_id, input_key)
);

-- ER-02 · 种子批次
CREATE TABLE seed_imports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operator_id bigint NOT NULL REFERENCES members,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-02 · 原文身份
CREATE TABLE resources (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint REFERENCES sources,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    approved_source text
);

-- ER-02 · 原文主地址和别名
CREATE TABLE resource_addresses (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    normalized_url text NOT NULL UNIQUE,
    resource_id bigint REFERENCES resources,
    address_role text NOT NULL DEFAULT 'unassigned' CHECK (address_role IN ('primary','alias','unassigned')),
    CHECK ((resource_id IS NULL) = (address_role = 'unassigned'))
);
CREATE UNIQUE INDEX uq_primary_url ON resource_addresses (resource_id) WHERE address_role = 'primary';

-- ER-02 · 原文版本
CREATE TABLE resource_versions (
    resource_id bigint NOT NULL REFERENCES resources,
    revision integer NOT NULL CHECK (revision > 0),
    fingerprint text NOT NULL,
    title text NOT NULL,
    summary text,
    author_name text,
    published_at timestamptz,
    PRIMARY KEY (resource_id, revision),
    UNIQUE (resource_id, fingerprint)
);
ALTER TABLE posts ADD CONSTRAINT fk_public_version FOREIGN KEY (resource_id, public_revision) REFERENCES resource_versions (resource_id, revision) MATCH FULL;

-- ER-02 · 待发布候选
CREATE TABLE candidates (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    address_id bigint REFERENCES resource_addresses,
    origin_source_id bigint REFERENCES sources,
    origin_draft_id bigint REFERENCES posts,
    title text,
    summary text,
    review_reason text NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','linked','published','returned','merged')),
    merged_into bigint REFERENCES candidates,
    resolved_resource_id bigint REFERENCES resources,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    review_version integer NOT NULL DEFAULT 1 CHECK (review_version > 0),
    review_board_id bigint REFERENCES boards,
    review_source text,
    attribution text,
    CHECK ((status = 'merged') = (merged_into IS NOT NULL)),
    CHECK (id <> merged_into),
    CHECK ((status IN ('published','linked')) = (resolved_resource_id IS NOT NULL)),
    CHECK (status NOT IN ('published','linked') OR address_id IS NOT NULL)
);
CREATE UNIQUE INDEX uq_pending_address ON candidates (address_id) WHERE status = 'pending' AND address_id IS NOT NULL;

-- ER-02 · 当前送审稿归属
CREATE TABLE candidate_drafts (
    draft_id bigint PRIMARY KEY REFERENCES posts,
    candidate_id bigint NOT NULL REFERENCES candidates
);

-- ER-02 · 相似原文
CREATE TABLE candidate_matches (
    candidate_id bigint NOT NULL REFERENCES candidates,
    resource_id bigint NOT NULL REFERENCES resources,
    similarity numeric(8,7) NOT NULL CHECK (similarity BETWEEN 0 AND 1),
    matched_revision integer,
    CONSTRAINT fk_match_version FOREIGN KEY (resource_id, matched_revision) REFERENCES resource_versions (resource_id, revision),
    PRIMARY KEY (candidate_id, resource_id)
);

-- ER-02 · 每次输入及回执
CREATE TABLE intake_records (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint REFERENCES members,
    seed_id bigint REFERENCES seed_imports,
    run_id bigint REFERENCES harvest_runs,
    input_key text NOT NULL,
    draft_id bigint REFERENCES posts,
    original_url text,
    submitted_data jsonb NOT NULL,
    address_id bigint REFERENCES resource_addresses,
    candidate_id bigint REFERENCES candidates,
    resource_id bigint REFERENCES resources,
    initial_outcome text NOT NULL CHECK (initial_outcome IN ('published','linked','pending','failed')),
    outcome text NOT NULL CHECK (outcome IN ('published','linked','pending','returned','failed')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    original_candidate_id bigint REFERENCES candidates,
    CHECK (num_nonnulls(member_id, seed_id, run_id) = 1),
    CHECK (draft_id IS NULL OR member_id IS NOT NULL),
    CHECK (outcome <> 'pending' OR candidate_id IS NOT NULL),
    CHECK (outcome NOT IN ('published','linked') OR resource_id IS NOT NULL),
    FOREIGN KEY (run_id, input_key) REFERENCES harvest_items,
    UNIQUE (member_id, input_key),
    UNIQUE (run_id, input_key),
    UNIQUE (seed_id, input_key)
);

-- ER-02 · 人工审核决定
CREATE TABLE intake_decisions (
    candidate_id bigint PRIMARY KEY REFERENCES candidates,
    reviewer_id bigint NOT NULL REFERENCES members,
    outcome text NOT NULL CHECK (outcome IN ('approve','return','link')),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-03 · 每次评价提交
CREATE TABLE vote_submissions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    member_id bigint NOT NULL REFERENCES members,
    direction text NOT NULL CHECK (direction IN ('positive','negative')),
    eligibility text NOT NULL CHECK (eligibility IN ('personal','regular','trusted')),
    status text NOT NULL CHECK (status IN ('personal','pending','effective','excluded','inactive')),
    accepted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at timestamptz,
    CHECK ((ended_at IS NULL) = (status <> 'inactive')),
    CHECK (status = 'inactive' OR ((status = 'personal') = (eligibility = 'personal'))),
    CHECK (ended_at >= accepted_at)
);
CREATE UNIQUE INDEX uq_live_vote ON vote_submissions (post_id, member_id) WHERE ended_at IS NULL;
CREATE INDEX ix_window ON vote_submissions (post_id, direction, accepted_at, id) WHERE status IN ('effective','pending');

-- ER-03 · 单票复核
CREATE TABLE vote_reviews (
    submission_id bigint PRIMARY KEY REFERENCES vote_submissions,
    reviewer_id bigint NOT NULL REFERENCES members,
    verdict text NOT NULL CHECK (verdict IN ('confirm','exclude')),
    reason text NOT NULL,
    reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-03 · 个人不感兴趣
CREATE TABLE personal_filters (
    member_id bigint NOT NULL REFERENCES members,
    post_id bigint NOT NULL REFERENCES posts,
    PRIMARY KEY (member_id, post_id)
);

-- ER-03 · 精选候选历史
CREATE TABLE featured_candidates (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    basis text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    closed_at timestamptz,
    UNIQUE (post_id, id),
    CHECK (closed_at >= created_at)
);
CREATE UNIQUE INDEX uq_open_feature ON featured_candidates (post_id) WHERE closed_at IS NULL;

-- ER-03 · 精选提名
CREATE TABLE nominations (
    candidate_id bigint NOT NULL REFERENCES featured_candidates,
    member_id bigint NOT NULL REFERENCES members,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (candidate_id, member_id)
);

-- ER-03 · 精选与降权决定
CREATE TABLE featured_decisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES posts,
    candidate_id bigint,
    operator_id bigint REFERENCES members,
    action text NOT NULL CHECK (action IN ('approve','return','downrank','restore_featured','restore_normal','maintain_downrank')),
    approval_id bigint,
    reason text NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (post_id, id),
    FOREIGN KEY (post_id, candidate_id) REFERENCES featured_candidates (post_id, id),
    FOREIGN KEY (post_id, approval_id) REFERENCES featured_decisions (post_id, id),
    CHECK (operator_id IS NOT NULL OR action = 'downrank'),
    CHECK (action <> 'restore_featured' OR approval_id IS NOT NULL)
);

-- ER-03 · 榜单发布记录
CREATE TABLE featured_lists (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    publish_key text NOT NULL UNIQUE,
    local_day date NOT NULL,
    is_first boolean NOT NULL,
    published_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX uq_first_list ON featured_lists (local_day) WHERE is_first;

-- ER-03 · 榜单实际位置
CREATE TABLE placements (
    list_id bigint NOT NULL REFERENCES featured_lists,
    position integer NOT NULL CHECK (position > 0),
    post_id bigint NOT NULL REFERENCES posts,
    slot text NOT NULL CHECK (slot IN ('regular','explore')),
    approval_id bigint,
    FOREIGN KEY (post_id, approval_id) REFERENCES featured_decisions (post_id, id),
    PRIMARY KEY (list_id, position),
    UNIQUE (list_id, post_id)
);
CREATE INDEX ix_placement_history ON placements (post_id, list_id);

-- ER-04 · 举报案件
CREATE TABLE reports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reporter_id bigint NOT NULL REFERENCES members,
    post_id bigint REFERENCES posts,
    comment_id bigint REFERENCES comments,
    category text NOT NULL,
    description text NOT NULL,
    evidence text NOT NULL,
    priority integer NOT NULL DEFAULT 0,
    status text NOT NULL DEFAULT 'accepted' CHECK (status IN ('accepted','verifying','escalated','closed')),
    handler_id bigint REFERENCES members,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (num_nonnulls(post_id, comment_id) = 1),
    UNIQUE (id, post_id),
    UNIQUE (id, comment_id)
);

-- ER-04 · 内容处置与复核
CREATE TABLE moderation_decisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id bigint REFERENCES reports,
    prior_id bigint REFERENCES moderation_decisions,
    operator_id bigint NOT NULL REFERENCES members,
    post_id bigint REFERENCES posts,
    comment_id bigint REFERENCES comments,
    kind text NOT NULL CHECK (kind IN ('close','direct','restore')),
    action text NOT NULL CHECK (action IN ('dismiss','hide_post','hide_comment','withdraw','delete','restore','lock','unlock','pin','unpin','nominate','feature')),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (num_nonnulls(post_id, comment_id) = 1),
    CHECK (kind <> 'close' OR report_id IS NOT NULL),
    CHECK (kind <> 'direct' OR report_id IS NULL),
    CHECK ((kind = 'restore') = (prior_id IS NOT NULL)),
    CHECK ((kind = 'restore') = (action = 'restore')),
    CHECK (prior_id < id),
    CHECK (action IN ('dismiss','restore') OR ((action = 'hide_comment') = (comment_id IS NOT NULL))),
    UNIQUE (id, post_id),
    UNIQUE (id, comment_id),
    FOREIGN KEY (report_id, post_id) REFERENCES reports (id, post_id),
    FOREIGN KEY (report_id, comment_id) REFERENCES reports (id, comment_id),
    FOREIGN KEY (prior_id, post_id) REFERENCES moderation_decisions (id, post_id),
    FOREIGN KEY (prior_id, comment_id) REFERENCES moderation_decisions (id, comment_id)
);
CREATE UNIQUE INDEX uq_report_closure ON moderation_decisions (report_id) WHERE kind = 'close';
CREATE UNIQUE INDEX uq_restore_once ON moderation_decisions (prior_id) WHERE kind = 'restore';

-- ER-04 · 追加式审计
CREATE TABLE audit_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operator_id bigint REFERENCES members,
    task_key text,
    target_kind text NOT NULL,
    target_key text NOT NULL,
    action text NOT NULL,
    before_data jsonb NOT NULL,
    after_data jsonb NOT NULL,
    reason text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (num_nonnulls(operator_id, task_key) = 1)
);
CREATE INDEX ix_audit_target ON audit_logs (target_kind, target_key, occurred_at);

-- ER-04 · 知识条目
CREATE TABLE knowledge_entries (
    post_id bigint PRIMARY KEY REFERENCES posts,
    outdated boolean NOT NULL DEFAULT false,
    added_by bigint NOT NULL REFERENCES members,
    added_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-04 · 技术专题
CREATE TABLE topics (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL,
    cover_url text,
    intro text,
    editor_id bigint NOT NULL REFERENCES members
);

-- ER-04 · 专题目录
CREATE TABLE topic_entries (
    topic_id bigint NOT NULL REFERENCES topics,
    post_id bigint NOT NULL REFERENCES knowledge_entries,
    position integer NOT NULL CHECK (position > 0),
    PRIMARY KEY (topic_id, post_id),
    UNIQUE (topic_id, position) DEFERRABLE INITIALLY DEFERRED
);

-- ER-04 · 版本与勘误
CREATE TABLE corrections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id bigint NOT NULL REFERENCES knowledge_entries,
    applies_to text NOT NULL,
    note text NOT NULL,
    editor_id bigint NOT NULL REFERENCES members,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-04 · 通知事件
CREATE TABLE notification_events (
    event_key text PRIMARY KEY,
    kind text NOT NULL,
    object_key text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- ER-04 · 收件箱投递
CREATE TABLE inbox_items (
    event_key text NOT NULL REFERENCES notification_events,
    member_id bigint NOT NULL REFERENCES members,
    delivered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    read_at timestamptz,
    archived_at timestamptz,
    PRIMARY KEY (event_key, member_id)
);
CREATE INDEX ix_inbox ON inbox_items (member_id, delivered_at DESC, event_key);

COMMIT;
