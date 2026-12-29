# 用户故事追溯与测试报告

[用户故事](https://github.com/laiduo12345/SECourseDesign/issues?q=is%3Aissue%20label%3Astory) · [需求矩阵](../requirements-traceability-v1.md) · [设计矩阵](../design/traceability.md) · [测试计划](README.md) · [用例库](cases.md) · [实测结果](#实测结果)

## 故事追溯

需求编号链接到 SRS v1.0，用例编号链接到分析矩阵。实现列给出 PR 和代表提交，横线表示本报告不列实现证据。测试用例表示设计覆盖，实测范围以对应故事的记录为准。

| 故事 | 需求与用例 | 分析模型 | 实现 PR 与提交 | 测试用例 |
| --- | --- | --- | --- | --- |
| [#5](https://github.com/laiduo12345/SECourseDesign/issues/5) [US-01](#us-01) 注册与退出 | [FR-01](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L56)、[UC-01](../requirements-traceability-v1.md#uc-01) | [SQ-05](../../models/sequence-auth-publish.mmd) | [#88](https://github.com/laiduo12345/SECourseDesign/pull/88) [cde460c](https://github.com/laiduo12345/SECourseDesign/commit/cde460cf53bb9e93cd3ac61df5e66056546598e7)、[#97](https://github.com/laiduo12345/SECourseDesign/pull/97) [7314959](https://github.com/laiduo12345/SECourseDesign/commit/7314959b0f9ef11c9e94ebf123660ecec142bedd) | [AT-06](cases.md#at-06) |
| [#6](https://github.com/laiduo12345/SECourseDesign/issues/6) [US-02](#us-02) 保存与发布草稿 | [FR-04](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L59)、[UC-04](../requirements-traceability-v1.md#uc-04) | [SQ-05](../../models/sequence-auth-publish.mmd)、[ST-01](../../models/state-post-publication.mmd) | [#89](https://github.com/laiduo12345/SECourseDesign/pull/89) [ac7d87b](https://github.com/laiduo12345/SECourseDesign/commit/ac7d87b3bfbe2116bfeff0816fcc9f270fa89b9f)、[#84](https://github.com/laiduo12345/SECourseDesign/pull/84) [1ed5b72](https://github.com/laiduo12345/SECourseDesign/commit/1ed5b72934d747c855ee801b3036e2b2840ccabd)、[#106](https://github.com/laiduo12345/SECourseDesign/pull/106) [c5b3af9](https://github.com/laiduo12345/SECourseDesign/commit/c5b3af9e923532a0b184b222401abcf57af5303c)、[#104](https://github.com/laiduo12345/SECourseDesign/pull/104) [5afcca4](https://github.com/laiduo12345/SECourseDesign/commit/5afcca4ea7d3758da131307fd0426276359d649b) | [FT-02](cases.md#ft-02)、[IT-01](cases.md#it-01) |
| [#7](https://github.com/laiduo12345/SECourseDesign/issues/7) [US-03](#us-03) 推荐站外原文并找到已有讨论 | [FR-05](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L60)、[UC-05](../requirements-traceability-v1.md#uc-05) | [CL-02](../../models/class-intake.mmd)、[SQ-01](../../models/sequence-external-recommendation.mmd)、[ST-02](../../models/state-intake-candidate.mmd) | [#96](https://github.com/laiduo12345/SECourseDesign/pull/96) [ba08907](https://github.com/laiduo12345/SECourseDesign/commit/ba0890756b3d36d6fe1c8fc7d6da7105c0bb6a41)、[#92](https://github.com/laiduo12345/SECourseDesign/pull/92) [df2c8e1](https://github.com/laiduo12345/SECourseDesign/commit/df2c8e17c4bbb05430e507974e1f3593437bea47)、[#109](https://github.com/laiduo12345/SECourseDesign/pull/109) [3668dc1](https://github.com/laiduo12345/SECourseDesign/commit/3668dc1fb641bf56ac8cbc10b3e6c0014b75c875)、[#111](https://github.com/laiduo12345/SECourseDesign/pull/111) [df1a1ba](https://github.com/laiduo12345/SECourseDesign/commit/df1a1bad98a6f1159c794db9aa4b58b113ec5850) | [AT-10](cases.md#at-10)、[FT-10](cases.md#ft-10) |
| [#8](https://github.com/laiduo12345/SECourseDesign/issues/8) [US-04](#us-04) 私稿隔离 | [NFR-02](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L170)、[NFR-03](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L171)、[UC-04](../requirements-traceability-v1.md#uc-04)、[UC-22](../requirements-traceability-v1.md#uc-22) | [SQ-05](../../models/sequence-auth-publish.mmd)、[ST-01](../../models/state-post-publication.mmd) | [#89](https://github.com/laiduo12345/SECourseDesign/pull/89) [ac7d87b](https://github.com/laiduo12345/SECourseDesign/commit/ac7d87b3bfbe2116bfeff0816fcc9f270fa89b9f)、[#98](https://github.com/laiduo12345/SECourseDesign/pull/98) [3538dc0](https://github.com/laiduo12345/SECourseDesign/commit/3538dc0550010d3a510ef589991c0a36a4362524)、[#106](https://github.com/laiduo12345/SECourseDesign/pull/106) [3fc78de](https://github.com/laiduo12345/SECourseDesign/commit/3fc78de182eea17adaef7fadc1255999ac1d9f6f) | [FT-02](cases.md#ft-02)、[QT-02](cases.md#qt-02)、[QT-03](cases.md#qt-03) |
| [#9](https://github.com/laiduo12345/SECourseDesign/issues/9) [US-05](#us-05) 组合检索 | [FR-07](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L62)、[UC-07](../requirements-traceability-v1.md#uc-07) | [SQ-10](../../models/sequence-content-query.mmd) | [#98](https://github.com/laiduo12345/SECourseDesign/pull/98) [3538dc0](https://github.com/laiduo12345/SECourseDesign/commit/3538dc0550010d3a510ef589991c0a36a4362524)、[#99](https://github.com/laiduo12345/SECourseDesign/pull/99) [0b53879](https://github.com/laiduo12345/SECourseDesign/commit/0b53879c03f671818c230402a82dd7660dd330c3) | [FT-11](cases.md#ft-11) |
| [#10](https://github.com/laiduo12345/SECourseDesign/issues/10) [US-06](#us-06) 并发检索性能 | [NFR-01](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L169)、[UC-07](../requirements-traceability-v1.md#uc-07) | [SQ-10](../../models/sequence-content-query.mmd) | [#98](https://github.com/laiduo12345/SECourseDesign/pull/98) [3538dc0](https://github.com/laiduo12345/SECourseDesign/commit/3538dc0550010d3a510ef589991c0a36a4362524)、[#100](https://github.com/laiduo12345/SECourseDesign/pull/100) [3570c97](https://github.com/laiduo12345/SECourseDesign/commit/3570c9757ac74e725d1068d252d57749f796ad35) | [QT-01](cases.md#qt-01) |
| [#11](https://github.com/laiduo12345/SECourseDesign/issues/11) US-07 个人关注流 | [FR-03](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L58)、[UC-03](../requirements-traceability-v1.md#uc-03) | [SQ-09](../../models/sequence-personal-space.mmd)、[SQ-10](../../models/sequence-content-query.mmd) | — | [FT-07](cases.md#ft-07) |
| [#12](https://github.com/laiduo12345/SECourseDesign/issues/12) US-08 知识库版本与勘误 | [FR-15](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L70)、[UC-15](../requirements-traceability-v1.md#uc-15) | [CL-04](../../models/class-library-notifications.mmd)、[SQ-10](../../models/sequence-content-query.mmd) | — | [FT-08](cases.md#ft-08) |
| [#13](https://github.com/laiduo12345/SECourseDesign/issues/13) US-09 来源配置 | [FR-08](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L63)、[UC-08](../requirements-traceability-v1.md#uc-08) | [CL-02](../../models/class-intake.mmd)、[SQ-02](../../models/sequence-collection-recovery.mmd) | — | [FT-04](cases.md#ft-04) |
| [#14](https://github.com/laiduo12345/SECourseDesign/issues/14) US-10 订阅采集与去重 | [FR-09](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L64)、[UC-09](../requirements-traceability-v1.md#uc-09) | [SQ-02](../../models/sequence-collection-recovery.mmd) | — | [AT-01](cases.md#at-01)、[AT-02](cases.md#at-02)、[IT-04](cases.md#it-04) |
| [#15](https://github.com/laiduo12345/SECourseDesign/issues/15) US-11 审核新来源候选 | [FR-10](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L65)、[UC-10](../requirements-traceability-v1.md#uc-10) | [SQ-02](../../models/sequence-collection-recovery.mmd)、[ST-02](../../models/state-intake-candidate.mmd) | — | [AT-02](cases.md#at-02)、[FT-04](cases.md#ft-04) |
| [#16](https://github.com/laiduo12345/SECourseDesign/issues/16) US-12 采集中断恢复 | [NFR-04](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L172)、[UC-09](../requirements-traceability-v1.md#uc-09)、[UC-10](../requirements-traceability-v1.md#uc-10)、[UC-23](../requirements-traceability-v1.md#uc-23) | [SQ-02](../../models/sequence-collection-recovery.mmd) | — | [IT-02](cases.md#it-02)、[QT-04](cases.md#qt-04) |
| [#17](https://github.com/laiduo12345/SECourseDesign/issues/17) US-13 评价与撤回 | [FR-11](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L66)、[UC-11](../requirements-traceability-v1.md#uc-11) | [SQ-03](../../models/sequence-vote-feature.mmd)、[ST-04](../../models/state-value-vote.mmd) | — | [AT-03](cases.md#at-03)、[IT-05](cases.md#it-05) |
| [#18](https://github.com/laiduo12345/SECourseDesign/issues/18) US-14 精选裁定 | [FR-12](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L67)、[UC-12](../requirements-traceability-v1.md#uc-12) | [SQ-03](../../models/sequence-vote-feature.mmd)、[ST-06](../../models/state-featured.mmd) | — | [AT-03](cases.md#at-03)、[AT-09](cases.md#at-09) |
| [#19](https://github.com/laiduo12345/SECourseDesign/issues/19) US-15 低评与降权复核 | [FR-13](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L68)、[UC-13](../requirements-traceability-v1.md#uc-13) | [SQ-03](../../models/sequence-vote-feature.mmd)、[ST-06](../../models/state-featured.mmd) | — | [AT-13](cases.md#at-13)、[FT-12](cases.md#ft-12) |
| [#20](https://github.com/laiduo12345/SECourseDesign/issues/20) US-16 编排技术专题 | [FR-14](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L69)、[UC-14](../requirements-traceability-v1.md#uc-14) | [CL-04](../../models/class-library-notifications.mmd) | — | [AT-04](cases.md#at-04)、[FT-08](cases.md#ft-08) |
| [#21](https://github.com/laiduo12345/SECourseDesign/issues/21) [US-17](#us-17) 采纳与改选 | [FR-06](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L61)、[UC-06](../requirements-traceability-v1.md#uc-06) | [ST-05](../../models/state-adoption.mmd)、[SQ-07](../../models/sequence-adoption-notification.mmd) | [#86](https://github.com/laiduo12345/SECourseDesign/pull/86) [85822a3](https://github.com/laiduo12345/SECourseDesign/commit/85822a3d09020a97ab43bbae54fc0b5f5bbb4412)、[#102](https://github.com/laiduo12345/SECourseDesign/pull/102) [e812dce](https://github.com/laiduo12345/SECourseDesign/commit/e812dce8e80829274361d1a974389e31d1554cc3) | [FT-03](cases.md#ft-03)、[AT-05](cases.md#at-05) |
| [#22](https://github.com/laiduo12345/SECourseDesign/issues/22) [US-18](#us-18) 举报与处理结果 | [FR-17](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L72)、[UC-17](../requirements-traceability-v1.md#uc-17) | [SQ-04](../../models/sequence-report-restore.mmd)、[ST-03](../../models/state-report.mmd) | [#103](https://github.com/laiduo12345/SECourseDesign/pull/103) [e761e0f](https://github.com/laiduo12345/SECourseDesign/commit/e761e0ffe490216be8b016219df3220424b5b4d9)、[541909b](https://github.com/laiduo12345/SECourseDesign/commit/541909b39eef07fa92ebb1ad8cbbf2a4e9f7f8a2) | [IT-03](cases.md#it-03)、[QT-06](cases.md#qt-06) |
| [#23](https://github.com/laiduo12345/SECourseDesign/issues/23) [US-19](#us-19) 隐藏与恢复 | [FR-18](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L73)、[UC-18](../requirements-traceability-v1.md#uc-18) | [SQ-06](../../models/sequence-direct-moderation.mmd)、[SQ-04](../../models/sequence-report-restore.mmd) | [#103](https://github.com/laiduo12345/SECourseDesign/pull/103) [e761e0f](https://github.com/laiduo12345/SECourseDesign/commit/e761e0ffe490216be8b016219df3220424b5b4d9)、[541909b](https://github.com/laiduo12345/SECourseDesign/commit/541909b39eef07fa92ebb1ad8cbbf2a4e9f7f8a2) | [FT-06](cases.md#ft-06)、[QT-02](cases.md#qt-02) |
| [#24](https://github.com/laiduo12345/SECourseDesign/issues/24) [US-20](#us-20) 通知时限 | [NFR-06](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L174)、[UC-06](../requirements-traceability-v1.md#uc-06)、[UC-17](../requirements-traceability-v1.md#uc-17)、[UC-20](../requirements-traceability-v1.md#uc-20) | [SQ-07](../../models/sequence-adoption-notification.mmd)、[SQ-04](../../models/sequence-report-restore.mmd) | [#103](https://github.com/laiduo12345/SECourseDesign/pull/103) [e761e0f](https://github.com/laiduo12345/SECourseDesign/commit/e761e0ffe490216be8b016219df3220424b5b4d9)、[541909b](https://github.com/laiduo12345/SECourseDesign/commit/541909b39eef07fa92ebb1ad8cbbf2a4e9f7f8a2) | [QT-06](cases.md#qt-06) |

## 实测结果

**I1 最终复验**　[汇总与复现步骤](i1/final/README.md) · [双账号空库](i1/final/browser/results.json) · [分页、采纳与外链](i1/final/browser/scenarios.json) · [分页压测](i1/final/qt01/summary.json)。应用提交为 `e1ade73`。以下各故事保留原开发阶段的提交和检查范围。

结果对应指定提交及样本。浏览器验收、自动化回归与性能测量分别列证。单个分支通过不代表整项跨迭代用例通过。[后端覆盖率](#后端覆盖率)按应用代码单独统计。

### <a id="us-01"></a>US-01 注册账号并在离开时安全退出

[#5](https://github.com/laiduo12345/SECourseDesign/issues/5) · 集成版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [会话与退出回归](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/backend/tests/identity/test_sessions.py)、[注册回归](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/backend/tests/identity/test_registration.py)

同一账号重复注册被拒，错误密码保持游客身份。退出后用原会话发帖返回 401，公开帖数不变。本条核对注册、登录与退出。AT-06 的游客发帖拒绝另见接口测试。

### <a id="us-02"></a>US-02 把故障复盘存为草稿并发布

[#6](https://github.com/laiduo12345/SECourseDesign/issues/6) · 集成版本 [40aeb7a](https://github.com/laiduo12345/SECourseDesign/commit/40aeb7a4cc95b3405dc1f21a5d5303f0e85282cf) · [续写与发布重试](https://github.com/laiduo12345/SECourseDesign/blob/40aeb7a4cc95b3405dc1f21a5d5303f0e85282cf/frontend/src/views/DraftView.spec.ts)、[双账号验收](https://github.com/laiduo12345/SECourseDesign/pull/106)

带代码的半稿可重登续写。缺板块时保留正文并定位缺项，补齐后能从板块看到标签与高亮代码，修订沿用原帖地址。FT-02 取续写、缺项提示、发布和修订部分，IT-01 对照同键发布重试。

[发布冲突回归](../../backend/tests/community/test_publication.py)与[双账号空库实测](i1/72/README.md)分别核对旧稿版本和发布重试。

### <a id="us-03"></a>US-03 推荐站外原文并找到已有讨论

[#7](https://github.com/laiduo12345/SECourseDesign/issues/7) · 联验版本 [7a99e34](https://github.com/laiduo12345/SECourseDesign/commit/7a99e34dffbb3a0168443a453f106e8ecf3ec7cf) · [成员推荐与回执 #80](https://github.com/laiduo12345/SECourseDesign/issues/80) · [种子与单项复核 #79](https://github.com/laiduo12345/SECourseDesign/issues/79)

四项验收条件均通过。[FR-05](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L60)、[UC-05](../requirements-traceability-v1.md#uc-05) 的归并与复核规则见 [DD-02](../detail/intake.md)。[AT-10](cases.md#at-10)、[FT-10](cases.md#ft-10) 覆盖成员推荐的相似度边界和原文关联。裁定覆盖 [AT-07](cases.md#at-07) 的成员分支。订阅源并发采集另按 [IT-04](cases.md#it-04) 验证。

| 条件 | 实际结果 | 回归依据 |
| --- | --- | --- |
| 全新地址且相似度低于 0.80 | 最新列表与所属板块指向同一帖子，详情可见原文和推荐理由。 | [公开展示](../../backend/tests/intake/test_public_reading.py) |
| 等价地址 | 只增加跟踪参数或锚点时保留输入，返回已有讨论，公开帖数不变。 | [地址与相似度边界](../../backend/tests/intake/test_integration.py) |
| 两人并发推荐 | 两个账号分别收到回执，指向唯一公开帖。 | [并发事务](../../backend/tests/intake/test_transactions.py) |
| 不同地址且相似度恰为 0.80 | 重试复用待审回执，保留输入。审核前列表、板块及搜索无新增。确认重复后关联原帖，确认独立后只发布一次，退回时记录理由并恢复私有。 | [重试与输入保留](../../backend/tests/intake/test_recommendations.py) · [三种裁定](../../backend/tests/intake/test_seed_review.py) |

### <a id="us-04"></a>US-04 保护未发布草稿的隐私

[#8](https://github.com/laiduo12345/SECourseDesign/issues/8) · 集成版本 [40aeb7a](https://github.com/laiduo12345/SECourseDesign/commit/40aeb7a4cc95b3405dc1f21a5d5303f0e85282cf) · [私稿归属与重登](https://github.com/laiduo12345/SECourseDesign/blob/40aeb7a4cc95b3405dc1f21a5d5303f0e85282cf/backend/tests/drafts/test_drafts.py)、[双账号验收](https://github.com/laiduo12345/SECourseDesign/pull/106)

游客和另一成员通过搜索、公开链接和草稿链接均看不到私稿。另一成员修改返回 404，作者重登后可继续编辑并读回修改。QT-02 和 QT-03 在此仅对应跨账号改稿和私稿隔离。数据库重启与应用容器重建后的私稿恢复见 [#72 本机验收记录](i1/72/README.md)。

### <a id="us-05"></a>US-05 按关键词、板块和标签查找技术讨论

[#9](https://github.com/laiduo12345/SECourseDesign/issues/9) · 集成版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [筛选与游标回归](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/backend/tests/reading/test_reading.py)

两个板块共 28 条同词帖子，组合筛选命中 25 条，按 20 和 5 条分页，无重复或遗漏。仅私稿命中的词返回空结果。验证范围为 I1 常规入口的筛选、翻页和可见性。

### <a id="us-06"></a>US-06 多人同时检索时仍能及时看到结果

**I1 最终验收**　在 `e1ade73` 使用带页码的请求，20 并发下最新列表 70,532 次、P95 为 117.0909 毫秒，组合检索 18,853 次、P95 为 407.7345 毫秒。两组 5xx、超时与结果错误均为 0，均满足 NFR-01。[环境、校验规则与原始记录](i1/final/README.md#qt-01)。

**首次验收**　下列数据保留未传页码时的测量结果。

[#10](https://github.com/laiduo12345/SECourseDesign/issues/10) · 复算版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [测量汇总](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/docs/testing/qt01/summary.json)、[环境与复算](../../backend/perf/README.md)

使用 `qt01-v1` 样本，每组 20 并发。最新列表 20,892 次，P95 为 383.4348 毫秒。组合搜索 21,130 次，P95 为 356.3721 毫秒。两组 5xx 均为 0。实测 API 版本为 [3538dc0](https://github.com/laiduo12345/SECourseDesign/commit/3538dc0550010d3a510ef589991c0a36a4362524)。该样本不覆盖知识库。

[压测程序](https://github.com/laiduo12345/SECourseDesign/commit/ada1f802a85876f483ac93a8eb047125d6fc768b)通过本机 HTTPS 代理访问单进程 Uvicorn。PostgreSQL 18.4 分配 3 CPU 和 2 GiB 内存，数据位于 tmpfs。两组均无超时或客户端失败。环境和预热数据见[原始记录](qt01/)，结果仅适用于该环境。

### <a id="us-17"></a>US-17 在技术问答中标记实测有效的答案

[#21](https://github.com/laiduo12345/SECourseDesign/issues/21) · 集成版本 [1899002](https://github.com/laiduo12345/SECourseDesign/commit/18990025ae0402ba553d1458e0c680a09ff721bd) · [改选、越权与重放](https://github.com/laiduo12345/SECourseDesign/blob/18990025ae0402ba553d1458e0c680a09ff721bd/backend/tests/community/test_adoption.py)、[浏览器验收](#浏览器与数据库回归)

三账号实测首次采纳、改选及重建后仍仅第二个答案被采纳。自动化回归验证保留两次历史、第三方改选返回 403，旧回执不覆盖现状。AT-05 在此只核对采纳和改选权限。通知时延见 [#24](https://github.com/laiduo12345/SECourseDesign/issues/24)。

### <a id="us-18"></a>US-18 举报广告回复并跟踪处理结果

[#22](https://github.com/laiduo12345/SECourseDesign/issues/22) · 集成版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [举报与竞争结案回归](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/backend/tests/community/test_governance.py)、[三账号复验](#治理与通知)

三账号验证受理、证据、隐藏结案与双方通知。并发结案仅一份有效决定，重复提交不覆盖结论。IT-03 取竞争结案分支，QT-06 取结案通知分支。

### <a id="us-19"></a>US-19 在授权板块隐藏并恢复违规内容

[#23](https://github.com/laiduo12345/SECourseDesign/issues/23) · 集成版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [板块权限与失效决定](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/backend/tests/community/test_governance.py)、[三账号复验](#治理与通知)

越权操作被拒。授权隐藏后列表、搜索、旧链接均不可读。恢复后回到普通状态，可查审计，失效决定不能恢复新一轮隐藏。本条只核对隐藏、恢复、管辖权限与审计。锁帖、置顶和账号处置另验。

### <a id="us-20"></a>US-20 在十秒内收到回复、采纳与举报结案通知

[#24](https://github.com/laiduo12345/SECourseDesign/issues/24) · 集成版本 [e39b13a](https://github.com/laiduo12345/SECourseDesign/commit/e39b13a447be62593274f6d9360896c0d74e6fc0) · [30 条主动查收记录](https://github.com/laiduo12345/SECourseDesign/blob/e39b13a447be62593274f6d9360896c0d74e6fc0/docs/testing/i2/notifications.csv)、[三账号复验](#治理与通知)

回复、采纳、结案各 10 次。主动查收最大分别为 10.37、8.32、7.48 毫秒，重放均未重复投递。另一次前台自动刷新为 3.862 秒。30 条主动查收记录不含前台轮询等待，与单次自动刷新观察分列。

## 治理与通知

[#103](https://github.com/laiduo12345/SECourseDesign/pull/103) · [举报队列](i2/moderation.png) · [收件箱](i2/inbox.png) · [权限与并发回归](../../backend/tests/community/test_governance.py)

普通成员甲发帖，乙回复，甲举报乙的回复。授权版主核对受理快照并隐藏结案，甲乙查收通知。版主再引用有效决定恢复，核对回复可见、案件仍结案、未读数可清零。重复提交时，每个事件与接收者只对应一条收件记录。

- 公开外链证据固定到受理时的公开版本，切换版本不改变证据。并发互评可各提交一条评论和通知。多案分别结案，连续隐藏不重复改变可见性。
- 慢请求与乱序响应按请求归属更新页面，旧列表、旧错误不覆盖新查询。浏览器前台自动刷新与写入后立即主动查询分开测量。
- [浏览器主动查询](i2/notifications.csv)从收到写入成功响应开始计时。[TestClient 数据](i2/notifications-testclient.csv)从写请求发出前计至收件箱验证完成，包含往返和契约校验，不含浏览器轮询。两组均对回复、采纳、结案分别测量 10 次，口径不同，不合并统计。

## 浏览器与数据库回归

| 场景 | 实测与限制 | 依据 |
| --- | --- | --- |
| 登录与退出 | 重复注册失败，错误密码不建立会话，退出后旧会话不可写。 | [登录失败](i1/97-wrong.png) · [重复注册](i1/97-conflict.png) · [登录](i1/97-member.png) · [退出](i1/97-logout.png) |
| 阅读与作者操作 | 两档视口翻页无重复，隐藏后清空旧正文。修订保留原地址，旧词不再命中。删除返回 204，原地址返回 404。 | [阅读](i1/99-detail-360.png) · [编辑](i1/74-edit-360.png) · [冲突](i1/74-conflict-1280.png) · [删除](i1/74-delete-360.png) |
| 讨论、采纳与故障恢复 | 三会话同源访问，评论和答案重放无重复，改选后重建服务仍只有第二个答案被采纳。API 停机曾导致超时，调整代理后 10 秒内收到 503 JSON，重建后会话可读。 | [#102](https://github.com/laiduo12345/SECourseDesign/pull/102) · [首次采纳](../../deploy/evidence/first-answer.png) · [改选](../../deploy/evidence/discussion.png) |
| 约束与竞争 | PostgreSQL 18.4 两次空库建表一致。竞争原文地址、当前票与首次结案时，一方提交使另一方收到 23505，一方回滚则另一方成功。 | [数据库约束验证](../../db/verify.py) · [原始记录](https://github.com/laiduo12345/SECourseDesign/blob/95738ea691b0e356b916f145273a0c0b63a3fb07/db/README.md?plain=1#L89-L99) |
| 迁移与权限 | PostgreSQL 18.6 两个空库升级到同一基线，重复装载不增数据。旧帖保留，受限角色不能建表或修改审计。重启后草稿编号、标题、正文、版本一致。 | [#95](https://github.com/laiduo12345/SECourseDesign/pull/95) · [迁移实测](https://github.com/laiduo12345/SECourseDesign/blob/95738ea691b0e356b916f145273a0c0b63a3fb07/db/README.md?plain=1#L101-L113) |

## 后端覆盖率

**I1 最终复验**　应用 `e1ade73`，后端 219 项通过。语句覆盖 2222/2293（96.90%），分支覆盖 564/634（88.96%）。详见[分组统计](i1/final/regression.json)和[执行命令](i1/final/README.md#复现方法)。下表保留原阶段记录。

应用提交 [95738ea](https://github.com/laiduo12345/SECourseDesign/commit/95738ea691b0e356b916f145273a0c0b63a3fb07)，Python 3.13、PostgreSQL 18、Coverage.py 7.18.1。运行 `backend/tests` 的 204 项测试全部通过。统计范围为 `backend/app`，不含前端、迁移与测试脚本。使用工具默认排除规则，没有额外排除业务模块。

| 模块 | 已执行语句 / 总语句 | 已覆盖分支 / 总分支 |
| --- | ---: | ---: |
| 身份与会话 | 329/337（97.63%） | 67/76（88.16%） |
| 草稿 | 201/204（98.53%） | 51/54（94.44%） |
| 社区与问答 | 341/347（98.27%） | 90/96（93.75%） |
| 外链与查重 | 681/719（94.71%） | 194/230（84.35%） |
| 阅读与检索 | 172/176（97.73%） | 35/40（87.50%） |
| 治理、通知及其他共享代码 | 439/455（96.48%） | 100/116（86.21%） |
| **合计** | 2163/2238（96.65%） | 537/612（87.75%） |

未覆盖路径包括[种子导入时查重策略不可用](https://github.com/laiduo12345/SECourseDesign/blob/95738ea691b0e356b916f145273a0c0b63a3fb07/backend/app/intake/review.py#L55-L57)和[排名游标校验](https://github.com/laiduo12345/SECourseDesign/blob/95738ea691b0e356b916f145273a0c0b63a3fb07/backend/app/reading/service.py#L106-L113)。按[后端说明](../../backend/README.md)安装开发依赖并配置隔离的 `TEST_DATABASE_URL`，在仓库根目录复现。

```sh
python -m pip install coverage==7.18.1
python -m coverage run --branch --source=backend/app -m pytest -q backend/tests
python -m coverage report -m
```
