# 设计追溯矩阵

[需求基线](../srs.md) · [分析模型反查](../requirements-traceability-v1.md#model-index) · [概要设计](README.md)

从用例编号进入原有矩阵可查看完整类、状态与协作关系。下表补充设计阶段的主要表、OpenAPI operationId 与验收出口。表列举关键实体，完整字段按 ER 编号查阅。UC-22、23 为跨用例验证，FR-22 对应 UC-24。E 为后续扩展。

## 功能与用例

| 用例 | 需求 | 设计与场景 | 核心表 | 接口操作 | 验收重点 |
| --- | --- | --- | --- | --- | --- |
| [UC-01](../requirements-traceability-v1.md#uc-01) 账号与退出 | FR-01 | ER-01 SQ-05 | `members`、`sessions` | `register`、`session`、`login`、`logout` | AC-06，退出后旧令牌不能发帖 |
| [UC-02](../requirements-traceability-v1.md#uc-02) 个人资料 | FR-02 | ER-01 SQ-09 | `profiles`、`posts` | `profile`、`editProfile` | 仅本人可编辑，贡献按当前权限读取 |
| [UC-03](../requirements-traceability-v1.md#uc-03) 个人空间 | FR-03 | ER-01、ER-02 SQ-09、SQ-10 | `bookmarks`、`follow_authors`、`follow_tags`、`follow_sources`、`browsing_history` | `bookmarks`、`bookmark`、`unbookmark`、`follows`、`follow`、`unfollow`、`history`、`clearHistory` | 取消一路关注仍保留其他命中 |
| [UC-04](../requirements-traceability-v1.md#uc-04) 投稿与管理 | FR-04 | ER-01 SQ-05 | `posts`、`external_drafts`、`publication_actions` | `saveDraft`、`drafts`、`draft`、`replaceDraft`、`removeDraft`、`publish`、`editPost`、`deletePost` | AC-06、AC-08，拒绝和保存不消耗额度 |
| [UC-05](../requirements-traceability-v1.md#uc-05) 推荐外链 | FR-05 | ER-01、ER-02 SQ-01 | `intake_records`、`resource_addresses`、`resources` | `recommend`、`myReceipts`、`receipt` | AC-01、AC-07、AC-10，先规范化再比较相似度 |
| [UC-06](../requirements-traceability-v1.md#uc-06) 问答与采纳 | FR-06 | ER-01、ER-04 SQ-07 | `comments`、`answers`、`adoptions`、`adoption_requests` | `comments`、`addComment`、`answers`、`addAnswer`、`adopt` | AC-05，改选只保留一个当前标记 |
| [UC-07](../requirements-traceability-v1.md#uc-07) 入口和检索 | FR-07 | ER-01、ER-03 SQ-08、SQ-10 | `posts`、`tags`、`post_tags`、`boards` | `posts`、`readPost`、`catalog` | 先检查可见性再稳定分页 |
| [UC-08](../requirements-traceability-v1.md#uc-08) 来源维护 | FR-08 | ER-02 SQ-02 | `sources`、`source_suggestions` | `suggestSource`、`suggestions`、`sources`、`newSource`、`updateSource` | 新源人审，停用后不调度 |
| [UC-09](../requirements-traceability-v1.md#uc-09) 采集与去重 | FR-09 | ER-02 SQ-02 | `harvest_runs`、`harvest_items`、`resource_versions` | `harvest`、`runs`、`runItems` | AC-01、AC-02、AC-07，自动源疑似重复也送审 |
| [UC-10](../requirements-traceability-v1.md#uc-10) 审核与种子 | FR-10 | ER-02 SQ-01、SQ-02 | `candidates`、`candidate_drafts`、`candidate_matches`、`intake_decisions`、`seed_imports` | `seeds`、`candidates`、`completeCandidate`、`decideIntake`、`batchDecide` | AC-02、AC-07，重复决定不增帖 |
| [UC-11](../requirements-traceability-v1.md#uc-11) 评价和个人过滤 | FR-11 | ER-03 SQ-03 | `vote_submissions`、`personal_filters` | `vote`、`ignorePost`、`unignorePost` | AC-03、AC-09，个人过滤不改变全站票数 |
| [UC-12](../requirements-traceability-v1.md#uc-12) 提名精选 | FR-12 | ER-03 SQ-03 | `nominations`、`featured_candidates`、`featured_decisions` | `nominate`、`featureQueue`、`decideFeature` | AC-03、AC-11、AC-12，入池后仍需管理员批准 |
| [UC-13](../requirements-traceability-v1.md#uc-13) 排序和降权 | FR-13 | ER-03 SQ-03、SQ-08 | `featured_lists`、`placements`、`featured_decisions` | `posts`、`decideFeature` | AC-13，复核后撤榜或保留原有资格 |
| [UC-14](../requirements-traceability-v1.md#uc-14) 知识收录 | FR-14 | ER-04 SQ-04 | `topics`、`knowledge_entries`、`topic_entries` | `topics`、`newTopic`、`updateTopic`、`topicEntries`、`collect`、`reorder` | AC-04，同专题同原帖只出现一次 |
| [UC-15](../requirements-traceability-v1.md#uc-15) 检索勘误 | FR-15 | ER-04 SQ-10 | `corrections`、`knowledge_entries`、`posts` | `posts`、`knowledge`、`correct` | AC-04，过时提示、适用版本和原帖入口 |
| [UC-16](../requirements-traceability-v1.md#uc-16) 社区周报（E） | FR-16 | ER-04 CL-04 | `notification_events` | 扩展预留 | 扩展。编辑确认后发布，同一周报只产生一次通知。Digest 独立存储待扩展 |
| [UC-17](../requirements-traceability-v1.md#uc-17) 举报与核实 | FR-17 | ER-04 SQ-04 | `reports`、`moderation_decisions` | `report`、`reportStatus`、`reports`、`handle`、`closeReport` | AC-04，跨管辖移交，仅首个有效结案生效 |
| [UC-18](../requirements-traceability-v1.md#uc-18) 直接版务与账号 | FR-18 | ER-01、ER-04 SQ-06 | `board_grants`、`account_restrictions`、`audit_logs` | `direct`、`restore`、`restrict`、`roles` | AC-04，恢复原帖后不恢复置顶或精选 |
| [UC-19](../requirements-traceability-v1.md#uc-19) 防刷与资格 | FR-19 | ER-01、ER-03 SQ-03、SQ-05 | `publication_actions`、`vote_submissions`、`vote_reviews` | `voteQueue`、`reviewVote`、`vote` | AC-08、AC-09、AC-11～AC-13，窗口及撤回边界 |
| [UC-20](../requirements-traceability-v1.md#uc-20) 站内通知 | FR-20 | ER-04 SQ-04、SQ-07 | `notification_events`、`inbox_items` | `inbox`、`noticeAction`、`announce` | AC-05，事件重放不改变已读状态 |
| [UC-21](../requirements-traceability-v1.md#uc-21) 运营审计 | FR-21 | ER-02、ER-04 SQ-02、SQ-06 | `harvest_runs`、`intake_records`、`audit_logs` | `stats`、`audit` | 从汇总追查原任务或人工决定 |
| [UC-22](../requirements-traceability-v1.md#uc-22) 权限隔离 | NFR-02 | ER-01、ER-04 SQ-05、SQ-06 | `sessions`、`board_grants` | `session`、`direct`、`publish` | AC-06，越权不改变对象 |
| [UC-23](../requirements-traceability-v1.md#uc-23) 中断恢复 | NFR-04 | ER-02 SQ-02 | `harvest_runs`、`harvest_items`、`intake_records` | `retryHarvest`、`runItems` | 已写未确认时按同批条目补缺 |
| [UC-24](../requirements-traceability-v1.md#uc-24) AI 建议（E） | FR-22 | ER-02 CL-02 | `candidates` | 扩展预留 | 扩展。建议可编辑和丢弃，超时转人工，不授予发布资格 |

## 质量约束与验证安排

| 需求 | 设计责任 | 验收安排和证据 |
| --- | --- | --- |
| NFR-01 性能 | reading · ER-01、04 · [ADR-04](../adr/ADR-04-search-authorization.md) | 同机同版固定 1 万公开内容、1000 账号、10 板块。20 并发，预热 1 分钟，测 5 分钟。最新、组合检索各至少 500 次，分别 P95 ≤ 2 秒、服务端错误率 < 1%。外部采集单测 |
| NFR-02 授权 | identity · ER-01 · [ADR-06](../adr/ADR-06-api-session-deployment.md) | 游客、退出后旧会话、跨成员、跨板块、普通成员加精。核查拒绝前后原值、带盐口令散列和日志脱敏 |
| NFR-03 隐私 | community、intake · ER-01、02、04 · [ADR-01](../adr/ADR-01-frontend.md)、[ADR-06](../adr/ADR-06-api-session-deployment.md) | 跨账号访问私有稿、历史、通知应拒绝。活动脚本无效，重定向至受限地址的采集被拒 |
| NFR-04 一致性 | intake、curation、notifications · ER-01～04 · [ADR-02](../adr/ADR-02-backend-architecture.md)、[ADR-03](../adr/ADR-03-database.md)、[ADR-05](../adr/ADR-05-collection-notification.md) | DB-01 检查唯一键、恢复、重放与并发。应用阶段在任务未确认时注入中断，单源超时最多自动重试 3 次，其他源仍完成 |
| NFR-05 适配 | Vue · [ADR-01](../adr/ADR-01-frontend.md) | 1280 与 360 CSS 像素分别走查搜索、推荐、举报。键盘导航、焦点、错误及过时提示、无横向裁切 |
| NFR-06 通知 | notifications · ER-04 · [ADR-05](../adr/ADR-05-collection-notification.md) | 回复、采纳、结案各 10 次，从业务提交至刷新可见 ≤ 10 秒。重试后未读数不增加 |
| NFR-07 审计 | moderation · ER-04 · [ADR-02](../adr/ADR-02-backend-architecture.md) | 抽查通过、退回、隐藏、恢复、权限调整和自动发布。人或任务、目标、理由、前后状态齐全，普通用户改写失败 |
| NFR-08 降级 | intake · ER-02 · [ADR-05](../adr/ADR-05-collection-notification.md) | 同一轮混入失效订阅，正常源继续。启用扩展时模拟 AI 超时，人工审核与已发布内容不受影响 |

数据库脚本与契约验证只覆盖相应结构和局部行为。上述端到端指标以编码后的实测记录为准。
