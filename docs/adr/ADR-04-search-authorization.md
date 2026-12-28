# ADR-04　检索与权限

[评审记录](../design/review.md)　·　[决策目录](README.md)　·　[系统架构](../design/architecture.md)

## 选了什么

首版使用 PostgreSQL 关系查询。对可读原帖的标题 `posts.title`、可公开正文或摘要和标签 `tags.name` 按字面子串匹配，转义通配符，标签使用存在性查询以避免重复。根据入口、访问者可见性和组合筛选条件确定结果集，再分页。最新列表按发布时间和 ID 倒序排列。

2026-12-28 按 [#54 评审意见](https://github.com/laiduo12345/SECourseDesign/pull/54#pullrequestreview-6505735312) 核对 [I1 检索实现](../../backend/app/reading/service.py)。站内帖检索 `posts.body_markdown`，外链帖按 `posts.public_revision` 读取 `resource_versions.summary`，防止检索到草稿笔记或未公开的新版本。作者修订由[应用服务](../../backend/app/community/management.py)显式更新 `posts.updated_at`。

同一原帖须先通过可见性判定，私有草稿、未公开的原文版本和审核快照不参与公共检索。知识库入口默认按 `knowledge_entries.added_at DESC, posts.id DESC` 排序。选择 updated 时用 `posts.updated_at` 替代收录时间。下一页用上一页末项的时间和编号做严格小于比较。

关注流按当前成员分别查询 `follow_authors`、`follow_tags`、`follow_sources`，经作者、帖子标签和原文来源判断是否命中。用 EXISTS 或先对帖子编号去重，再取当前可读的帖子并分页。I3 另记关注数、命中率及 EXPLAIN (ANALYZE, BUFFERS) 结果。若按作者过滤产生大量无效扫描，再用相同数据比较公开帖上 `(author_id, published_at DESC, id DESC)` 的部分索引。关注流单列观察，不改变 NFR-01 的两项基准。

## 为什么

原帖被隐藏后，搜索、专题和首页必须同时停止展示正文。查询直接读取原帖当前状态，避免独立索引更新滞后导致越权展示。先过滤再分页，也能避免一页结果在剔除不可见帖子后出现空缺。

## 放弃了什么

暂不部署独立搜索引擎，首版不提供中文分词和全文相关性排名。按 NFR-01 分别测试最新列表及组合检索，把中文短词单列为样本。若响应时间未达标，先分析执行计划，再评估 pg_trgm 索引或专用搜索引擎。

---

相关需求　[NFR-01](../requirements-traceability-v1.md#nfr-01) · [NFR-02](../requirements-traceability-v1.md#nfr-02)
