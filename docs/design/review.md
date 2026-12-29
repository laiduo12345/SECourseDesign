# DevForum 概要设计评审单

评审范围包括概要设计、[架构决策](../adr/README.md)、数据模型、数据库脚本与接口契约。每项结论对应表内被审提交。GitHub Review、讨论留言与正式签字分别记录。

| PR 与被审提交 | 范围 | GitHub Review | 补充评论 |
| --- | --- | --- | --- |
| [#42](https://github.com/laiduo12345/SECourseDesign/pull/42) · `0b78cf8` | 架构与 ADR | [22ays 提出澄清意见](https://github.com/laiduo12345/SECourseDesign/pull/42#pullrequestreview-6405853880) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/42#issuecomment-7831415707) |
| [#43](https://github.com/laiduo12345/SECourseDesign/pull/43) · `5102535` | 社区与问答 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/43#pullrequestreview-6405980107) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/43#issuecomment-7832810156) |
| [#44](https://github.com/laiduo12345/SECourseDesign/pull/44) · `2724b3b` | 外链与采集 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/44#pullrequestreview-6405989272) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/44#issuecomment-7832836746) |
| [#45](https://github.com/laiduo12345/SECourseDesign/pull/45) · `8d9a3ff` | 评价与精选 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/45#pullrequestreview-6405997238) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/45#issuecomment-7832848452) |
| [#46](https://github.com/laiduo12345/SECourseDesign/pull/46) · `2905d07` | 治理与通知 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/46#pullrequestreview-6406004637) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/46#issuecomment-7832880327) |
| [#47](https://github.com/laiduo12345/SECourseDesign/pull/47) · `7d7ec16` | 建表与并发约束 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/47#pullrequestreview-6406032727) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/47#issuecomment-7832911985) |
| [#48](https://github.com/laiduo12345/SECourseDesign/pull/48) · `a2e0967` | 接口契约 | [22ays 提出澄清意见](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405891719) | [LiuHaonuo 留言通过](https://github.com/laiduo12345/SECourseDesign/pull/48#issuecomment-7832519190) |
| [#49](https://github.com/laiduo12345/SECourseDesign/pull/49) · `a4a4bf7` | 规约与追溯 | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/49#pullrequestreview-6406079933) | 无其他留言 |

## 修订与复核

[#54](https://github.com/laiduo12345/SECourseDesign/pull/54) 的 [e1c81d3](https://github.com/laiduo12345/SECourseDesign/commit/e1c81d3c80163048be47e6dfd6b5239bacc45c49) 修订接口契约、手册和 ADR-04。[22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/54#pullrequestreview-6505735312)，[LiuHaonuo 留言同意合并](https://github.com/laiduo12345/SECourseDesign/pull/54#issuecomment-8057355669)。[22ays 在 #61 确认接口侧 R4](https://github.com/laiduo12345/SECourseDesign/pull/61#pullrequestreview-6505775318)。

| 原意见 | 处理与复核结论 | 实现和验证范围 |
| --- | --- | --- |
| [22ays · #42](https://github.com/laiduo12345/SECourseDesign/pull/42#pullrequestreview-6405853880) 提出检索字段和关注流性能口径不明确 | [ADR-04](../adr/ADR-04-search-authorization.md) 明确标题、正文或可展示摘要、标签。关注流去重和索引评估单列，保留 NFR-01 原有两项基准。 | [#9](https://github.com/laiduo12345/SECourseDesign/issues/9) 覆盖公开组合检索，[#10](https://github.com/laiduo12345/SECourseDesign/issues/10) 留有两组测量。关注流另按 I3 验证。 |
| [1608472939 · #46](https://github.com/laiduo12345/SECourseDesign/pull/46#pullrequestreview-6405259891) 提出再次隐藏后不能引用首次决定恢复 | [恢复契约](../../api/reference/05-governance.md#op-restore) 复查当前生效决定。旧请求重放只返回回执，用新键引用失效决定返回 409。 | [#23](https://github.com/laiduo12345/SECourseDesign/issues/23) · FT-06 · [旧决定与板块权限回归](../../backend/tests/community/test_governance.py)。 |
| [1608472939 · #48](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405260499) 提出旧采纳回执可能覆盖新状态 | [采纳契约](../../api/reference/02-community.md#op-adopt) 要求客户端重新查询答案，依据当前标记展示。 | [#21](https://github.com/laiduo12345/SECourseDesign/issues/21) · FT-03 · [采纳重放](../../backend/tests/community/test_adoption.py)及[前端重试](../../frontend/src/community/Discussion.retry.spec.ts)。 |
| [22ays · #48](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405891719) 要求明确默认排序及知识库翻页 | [检索契约](../../api/reference/02-community.md#op-posts) 默认 latest。知识库按收录时间和帖子号倒序，updated 按更新时间和帖子号倒序。 | FT-11 见[常规分页测试](../../backend/tests/reading/test_reading.py)。FT-08 覆盖知识库排序。 |

### 检索实现与设计的差异

[e91498e](https://github.com/laiduo12345/SECourseDesign/commit/e91498ec09df05001a1fc94881361dd8908a5ead) 修订了检索字段说明。外链摘要取自与公开版本匹配的 `resource_versions.summary`，站内正文取自 `posts.body_markdown`。见 [检索表达式与版本连接](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/app/reading/service.py#L39-L50) 和 [公开版本回归](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/tests/reading/test_reading.py#L139-L159)。作者修订由 [管理服务](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/app/community/management.py#L90-L99) 显式写入 `updated_at`。

架构负责人及教师的签字仅以本人记录为准。见[详细设计评审单](../detail/review.md)与[需求变更](../requirements-changes.md)。

**AI 使用说明。** OpenAI Codex 辅助梳理需求、比较方案、编写图源与文档、生成 SQL 和接口契约并执行自动检查。人工评审及处理依据见上表。
