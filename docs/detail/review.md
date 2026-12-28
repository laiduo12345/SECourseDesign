# DevForum 详细设计评审单

[被审材料与图源](README.md) · [概要设计评审单](../design/review.md) · [需求基线与变更](../requirements-changes.md) · [协作规范](../project-operation-rules.md)

2026-12-25，组内评审了详细设计、部署、迭代和测试材料，合入 `dev` 的集成版本为 [87b2c8d](https://github.com/laiduo12345/SECourseDesign/commit/87b2c8d6fcae29e0d3587d1853d7fb822ed3f8de)。2026-12-26，[LiuHaonuo 批准发布 PR #87](https://github.com/laiduo12345/SECourseDesign/pull/87#pullrequestreview-6512481370)，随后合入 `main`（[6ec1d0b](https://github.com/laiduo12345/SECourseDesign/commit/6ec1d0babe69cd2c05f3aa21b1f7a0efdff23b94)）。日期均为北京时间。下表区分原始 Review、讨论留言和后续验证。

## 逐项核验

| 编号与核验项 | 2026-12-25 的被审版本 | 评审人、结论和范围 |
| --- | --- | --- |
| R1 · DD-01 私稿归属、发布重试与冲突 | [#55](https://github.com/laiduo12345/SECourseDesign/pull/55) · [02d2861](https://github.com/laiduo12345/SECourseDesign/commit/02d286192c1587fc91182e3d528de3282be5e465) | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/55#pullrequestreview-6505790121)，确认与检索及接口侧无冲突。后续双账号投稿与隔离见 [#6](https://github.com/laiduo12345/SECourseDesign/issues/6)、[#8](https://github.com/laiduo12345/SECourseDesign/issues/8)。 |
| R2 · DD-02 规范地址、相似度与补采 | [#56](https://github.com/laiduo12345/SECourseDesign/pull/56) · [c3044b7](https://github.com/laiduo12345/SECourseDesign/commit/c3044b7ece315b11cb67cb67f40b2b0e9a477e85) | 合入 [a6ee51a](https://github.com/laiduo12345/SECourseDesign/commit/a6ee51aae347bed901925b344d9466b44a36f70d)，未查到本 PR 的独立 Review 或评论。[#44](https://github.com/laiduo12345/SECourseDesign/pull/44) 对 ER-02 的批准只覆盖数据模型。单项人工复核仍待确认。 |
| R3 · DD-03 评价窗口与撤榜 | [#57](https://github.com/laiduo12345/SECourseDesign/pull/57) · [e7a399e](https://github.com/laiduo12345/SECourseDesign/commit/e7a399e7424da70af2f579489fae9f0e02138586) | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/57#pullrequestreview-6505796788)，确认接口兼容性。Jiu-Sui2025 核对 59/60 秒边界，提出下表两项意见。 |
| R4 · 接口与治理 | [#61](https://github.com/laiduo12345/SECourseDesign/pull/61) · [375f9fb](https://github.com/laiduo12345/SECourseDesign/commit/375f9fbac72461f2c45ac60e722a3d104ac10b13)，对照 [#54](https://github.com/laiduo12345/SECourseDesign/pull/54) · [e1c81d3](https://github.com/laiduo12345/SECourseDesign/commit/e1c81d3c80163048be47e6dfd6b5239bacc45c49) | [22ays 确认 R4 并批准](https://github.com/laiduo12345/SECourseDesign/pull/61#pullrequestreview-6505775318)。旧采纳、失效恢复决定、知识库默认排序、关注流与摘要范围已核对，详见[概要评审单](../design/review.md)。 |
| R5 · DEP-01 网络、数据卷与恢复 | [#58](https://github.com/laiduo12345/SECourseDesign/pull/58) · [23f7bdd](https://github.com/laiduo12345/SECourseDesign/commit/23f7bddcff2526aa40f1befd87974c192c06d1b2) | [LiuHaonuo 留言确认 SVG](https://github.com/laiduo12345/SECourseDesign/pull/58#issuecomment-8057439582)，[22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/58#pullrequestreview-6505805991)。I1 启动和应用容器重建见[部署实测](../../deploy/README.md)。数据库重启和非作者复跑另按 [#72](https://github.com/laiduo12345/SECourseDesign/issues/72) 记录。 |
| R6 · 分工与风险 | [#59](https://github.com/laiduo12345/SECourseDesign/pull/59) · [84eabad](https://github.com/laiduo12345/SECourseDesign/commit/84eabade0e6f7bdc4b1710ff1480996b3ffa21b5) | [22ays 确认分工并批准](https://github.com/laiduo12345/SECourseDesign/pull/59#pullrequestreview-6505762559)，覆盖 #9～12、性能和隐私风险及 I1 样本。[LiuHaonuo 留言认可故事安排](https://github.com/laiduo12345/SECourseDesign/pull/59#issuecomment-8057410307)。 |
| R6 · 测试与追溯 | [#60](https://github.com/laiduo12345/SECourseDesign/pull/60) · [094e7df](https://github.com/laiduo12345/SECourseDesign/commit/094e7df62bfaa61e76539de5468fa728b2e9face) | [22ays 批准](https://github.com/laiduo12345/SECourseDesign/pull/60#pullrequestreview-6505743587)，运行映射检查并核对 FT-11、QT-01。[Jiu-Sui2025 核对 AT-11/12](https://github.com/laiduo12345/SECourseDesign/pull/60#pullrequestreview-6505419360)，[LiuHaonuo 留言认可测试设计](https://github.com/laiduo12345/SECourseDesign/pull/60#issuecomment-8057382248)。上述结论针对用例设计。 |

## 评审意见处理

2026-12-28 在 [e91498e](https://github.com/laiduo12345/SECourseDesign/commit/e91498ec09df05001a1fc94881361dd8908a5ead) 按以下原始意见补充设计和用例。原 PR 的批准仅适用于上表所列版本。

| 原始意见 | 处理结果 | 复核依据 |
| --- | --- | --- |
| Jiu-Sui2025 · [待审票复核权限](https://github.com/laiduo12345/SECourseDesign/pull/57#discussion_r5053351914) | [DD-03](curation.md) 将“审核员须有权限”具体化为“仅管理员可复核待审票”。 | 对齐 [reviewVote](../../api/reference/05-governance.md#op-reviewvote)。待运行时验证非管理员拒绝和重复复核。 |
| Jiu-Sui2025 · [集中评价的启用轮次](https://github.com/laiduo12345/SECourseDesign/pull/57#discussion_r5053357779) | 在 DD-03 的判断条件和窗口示例中标出 I3，I2 先验收基础评价。 | AC-03、11、12。第 59 秒仅第三票待审，第 60 秒三票有效。 |
| Jiu-Sui2025 · [个人过滤的观察入口和对照账号](https://github.com/laiduo12345/SECourseDesign/pull/60#discussion_r5053396330) | [AT-03](../testing/cases.md) 增加双账号查看同一版精选首页的步骤。 | 对照 FR-11、AC-03。批准前均不展示，批准后只有选择“不感兴趣”的读者看不到该推荐。 |

## 后续核验和签字范围

- **R2 的实现证据。** [相似度测试](../../backend/tests/dedup/test_dedup.py)覆盖 4/5 与 4/6，[推荐测试](../../backend/tests/intake/test_recommendations.py)覆盖同址关联、待审和回执权限。[单项复核](https://github.com/laiduo12345/SECourseDesign/issues/79)及[中断补采](https://github.com/laiduo12345/SECourseDesign/issues/16)分别核对裁定与恢复。还需记录不同地址并发送审时的事务重试开销。
- **FR-19。** 仍需确认重复文本的比较范围和有效时间，区分请求重放、合法引用与刷屏。若改变验收条件，按需求变更流程处理。
- **签字。** 接口侧确认见 R4，分工与样本的个人确认见 R6。未找到教师正式签字、架构负责人对完整规约定稿的签字或客户视角成员对全部用例放行的记录。后续按实际确认人、日期、版本和原始链接补充。

本次由 OpenAI Codex 汇总 GitHub 历史评论、核对版本并整理文档。原始评审人的结论以链接中的本人记录为准。
