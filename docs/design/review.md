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

## 评审意见处理与复测

| 来源 | 本轮拟修订内容 | 复核方法 |
| --- | --- | --- |
| #42 · 22ays | [ADR-04](../adr/ADR-04-search-authorization.md) 明确关键词涉及的列，单列关注流的查询与索引评估 | 设置仅正文或标签命中的记录，检查草稿不泄露、关注多路命中只出现一次。NFR-01 两项分别统计 |
| [#46 · 1608472939](https://github.com/laiduo12345/SECourseDesign/pull/46#pullrequestreview-6405259891) | [恢复契约](../../api/reference/05-governance.md#op-restore) 补上当前生效决定检查 | 隐藏、恢复、再次隐藏后，用新键引用第一次决定，预期 409。重放原恢复请求不改变当前状态 |
| [#48 · 1608472939](https://github.com/laiduo12345/SECourseDesign/pull/48#pullrequestreview-6405260499) | [采纳契约](../../api/reference/02-community.md#op-adopt) 明确回执与当前状态的区别 | 改选 B 后重放 A 的请求，重查答案后仍只有 B 被采纳 |
| #48 · 22ays | [检索契约](../../api/reference/02-community.md#op-posts) 补默认排序和知识库并列规则 | 构造收录与更新顺序相反的帖子，比较默认与 updated 各自的第二页，核对无重复、无遗漏 |

本轮修改需重新评审。表中列出的是预期结果，实际运行记录待应用实现后补充。架构决策人、接口负责人及规约评审人签字均待本人填写，需附日期、版本和结论。

## 复核步骤

1. 对各 PR 检查实际变更、关联需求、验证命令与结果。至少一位其他成员在 GitHub 上留下真实评审。
2. 记录问题涉及的设计编号、责任人、修订提交与复核结论。若涉及业务口径变更，按[仓库协作规范](../project-operation-rules.md)登记或关联需求 Issue 并重新评估。
3. 对应责任人确认架构决策和接口契约，规约评审通过后补充签字、日期及版本证据。未解决的意见保留在原讨论中。

## 关键场景复核

| 场景 | 预期结果 | 对照依据 |
| --- | --- | --- |
| 成员推荐与订阅采集同时命中同一规范地址 | 分别保存输入回执，只产生一个公开讨论帖 | AC-01、ER-02 |
| 两篇文章地址不同，相似度恰好为 0.80 | 先送审。管理员确认重复后将新地址转为别名，回执关联已有原文 | AC-07、AC-10 |
| 三名合资格成员在第 0、20、59 秒正评，另用相同初始数据将第三票改在第 60 秒提交 | 前者仅第三票待复核。后者首票已退出窗口但仍有效，三票均计分，帖子进入精选候选池 | AC-11、AC-12 |
| 被专题收录的帖子因举报被隐藏，随后复核恢复 | 隐藏时搜索、专题及旧链接均不返回正文。恢复后仍指向原帖，展示为常规、未置顶 | AC-04、ER-04 |

## AI 辅助说明

使用 OpenAI Codex 辅助梳理需求、比较方案、编写图源与文档、生成 SQL 和接口契约并执行自动检查。项目成员负责确认架构与接口、审核变更和批准合并。评审后据实登记人工修订、采纳比例和具体意见。
