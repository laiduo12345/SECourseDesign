# DevForum 概要设计评审单

本次评审覆盖概要设计 v1.0、[六项架构决策](../adr/README.md)、四个领域的数据模型、数据库脚本和接口契约。以下为 2026-12-18 的 GitHub 评审记录。2026-12-24 合入 `dev`，集成提交为 `abf50dc`。表内提交号标识被审版本。评论、批准与正式签字分别记录。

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

2026-12-25，[#54](https://github.com/laiduo12345/SECourseDesign/pull/54) 的 [e1c81d3](https://github.com/laiduo12345/SECourseDesign/commit/e1c81d3c80163048be47e6dfd6b5239bacc45c49) 修订接口契约、手册和 ADR-04。[22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/54#pullrequestreview-6505735312)，[LiuHaonuo 留言同意合并](https://github.com/laiduo12345/SECourseDesign/pull/54#issuecomment-8057355669)。[22ays 在 #61 确认接口侧 R4](https://github.com/laiduo12345/SECourseDesign/pull/61#pullrequestreview-6505775318)。以下按原意见列出设计结论和后续验证，日期为北京时间。

| 原意见 | 处理与复核结论 | 实现和验证范围 |
| --- | --- | --- |
| [22ays · #42](https://github.com/laiduo12345/SECourseDesign/pull/42#pullrequestreview-6405853880) 提出检索字段和关注流性能口径不明确 | [ADR-04](../adr/ADR-04-search-authorization.md) 明确标题、正文或可展示摘要、标签。关注流去重和索引评估单列，保留 NFR-01 原有两项基准。 | [#9](https://github.com/laiduo12345/SECourseDesign/issues/9) 覆盖公开组合检索，[#10](https://github.com/laiduo12345/SECourseDesign/issues/10) 留有两组测量。关注流执行计划仍属 I3。 |
| [1608472939 · #46](https://github.com/laiduo12345/SECourseDesign/pull/46#pullrequestreview-6405259891) 提出再次隐藏后不能引用首次决定恢复 | [恢复契约](../../api/reference/05-governance.md#op-restore) 复查当前生效决定。旧请求重放只返回回执，用新键引用失效决定返回 409。 | [#23](https://github.com/laiduo12345/SECourseDesign/issues/23) · FT-06 · [旧决定与板块权限回归](../../backend/tests/community/test_governance.py)。 |
| [1608472939 · #48](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405260499) 提出旧采纳回执可能覆盖新状态 | [采纳契约](../../api/reference/02-community.md#op-adopt) 要求客户端重新查询答案，依据当前标记展示。 | [#21](https://github.com/laiduo12345/SECourseDesign/issues/21) · FT-03 · [采纳重放](../../backend/tests/community/test_adoption.py)及[前端重试](../../frontend/src/community/Discussion.retry.spec.ts)。 |
| [22ays · #48](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405891719) 要求明确默认排序及知识库翻页 | [检索契约](../../api/reference/02-community.md#op-posts) 默认 latest。知识库按收录时间和帖子号倒序，updated 按更新时间和帖子号倒序。 | FT-11 已有[常规分页测试](../../backend/tests/reading/test_reading.py)。FT-08 的知识库排序留到 I3 验证。 |

### #54 的两项后续核查

2026-12-28 对照 [177b6b8](https://github.com/laiduo12345/SECourseDesign/commit/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3) 核查了两个非阻塞问题，[e91498e](https://github.com/laiduo12345/SECourseDesign/commit/e91498ec09df05001a1fc94881361dd8908a5ead) 同步说明。外链摘要取自与公开版本匹配的 `resource_versions.summary`，站内正文取自 `posts.body_markdown`。这与初稿中两者共用一列的假设有差异。见 [检索表达式与版本连接](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/app/reading/service.py#L39-L50) 和 [公开版本回归](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/tests/reading/test_reading.py#L139-L159)。作者修订由 [管理服务](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/backend/app/community/management.py#L90-L99) 显式写入 `updated_at`。

### 评审边界

[#87](https://github.com/laiduo12345/SECourseDesign/pull/87) 将设计和测试材料合入 `main`。架构负责人、教师等独立签字仅在有本人记录时登记。详见[详细设计评审单](../detail/review.md)。后续变更按[协作规范](../project-operation-rules.md)处理，涉及业务规则时更新[需求变更记录](../requirements-changes.md)。

## 关键场景复核

| 场景 | 预期结果 | 对照依据 |
| --- | --- | --- |
| 成员推荐与订阅采集同时命中同一规范地址 | 分别保存输入回执，只产生一个公开讨论帖 | AC-01、ER-02 |
| 两篇文章地址不同，相似度恰好为 0.80 | 先送审。管理员确认重复后将新地址转为别名，回执关联已有原文 | AC-07、AC-10 |
| 三名合资格成员在第 0、20、59 秒正评，另用相同初始数据将第三票改在第 60 秒提交 | 前者仅第三票待复核。后者首票已退出窗口但仍有效，三票均计分，帖子进入精选候选池 | AC-11、AC-12 |
| 被专题收录的帖子因举报被隐藏，随后复核恢复 | 隐藏时搜索、专题及旧链接均不返回正文。恢复后仍指向原帖，展示为常规、未置顶 | AC-04、ER-04 |

## AI 辅助说明

使用 OpenAI Codex 辅助梳理需求、比较方案、编写图源与文档、生成 SQL 和接口契约并执行自动检查。项目成员负责确认架构与接口、审核变更和批准合并。评审后据实登记人工修订、采纳比例和具体意见。
