# DevForum 详细设计规约

第 15 周 · 评审稿 · 概要设计基线 [abf50dc](https://github.com/laiduo12345/SECourseDesign/commit/abf50dc25bd88c80b532d10168e0e0ad93fed580)

[评审单](review.md) · [需求规格](../srs.md) · [概要设计](../design/README.md) · [设计追溯矩阵](../design/traceability.md) · [API 操作索引](../../api/README.md)

本规约说明一篇投稿如何从作者的私有草稿进入社区，如何与站外原文归并，以及何时可以进入精选。详细设计沿用模块化单体和单库事务，将三个关键构件的处理顺序、协作接口与异常结果细化到实现和测试可核对的程度。

## 评审材料

各项独立提交给 `dev`。点击材料查看被审提交中的固定版本，包括图源与 SVG。工作树路径供全部变更集成后查阅。评审时若分支有后续提交，请以对应 PR 的最新差异为准。

| 材料 | 评审入口 | 工作树路径 | 核对内容 |
| --- | --- | --- | --- |
| [评审意见与契约修订](https://github.com/laiduo12345/SECourseDesign/blob/e1c81d3c80163048be47e6dfd6b5239bacc45c49/docs/design/review.md) | [#54](https://github.com/laiduo12345/SECourseDesign/pull/54) | `docs/design/review.md` | 检索范围、排序、采纳与恢复重放 |
| [DD-01　社区投稿](https://github.com/laiduo12345/SECourseDesign/blob/02d286192c1587fc91182e3d528de3282be5e465/docs/detail/community.md) | [#55](https://github.com/laiduo12345/SECourseDesign/pull/55) | `docs/detail/community.md` | 作者、私有草稿、发布回执与滚动额度 |
| [DD-02　外链汇聚](https://github.com/laiduo12345/SECourseDesign/blob/c3044b7ece315b11cb67cb67f40b2b0e9a477e85/docs/detail/intake.md) | [#56](https://github.com/laiduo12345/SECourseDesign/pull/56) | `docs/detail/intake.md` | 规范地址、跨入口去重、候选和批次补缺 |
| [DD-03　评价与精选](https://github.com/laiduo12345/SECourseDesign/blob/e7a399e7424da70af2f579489fae9f0e02138586/docs/detail/curation.md) | [#57](https://github.com/laiduo12345/SECourseDesign/pull/57) | `docs/detail/curation.md` | 当前票、60 秒窗口、单票复核和撤榜 |
| [DEP-01　单机部署](https://github.com/laiduo12345/SECourseDesign/blob/23f7bddcff2526aa40f1befd87974c192c06d1b2/docs/detail/deployment.md) | [#58](https://github.com/laiduo12345/SECourseDesign/pull/58) | `docs/detail/deployment.md` | 端口、网络、卷、启动顺序和恢复演练 |
| [三轮迭代计划](https://github.com/laiduo12345/SECourseDesign/blob/c29586e17c89293d294dc9f907c2937db8b488be/docs/iterations.md) | [#59](https://github.com/laiduo12345/SECourseDesign/pull/59) | `docs/iterations.md` | 20 条故事的负责人、任务、验收、风险及回顾 |
| [测试计划](https://github.com/laiduo12345/SECourseDesign/blob/9cc63016b4c6c8a72b765e3737d292930ce450f7/docs/testing/README.md) | [#60](https://github.com/laiduo12345/SECourseDesign/pull/60) | `docs/testing/README.md` | 分层策略、样本、性能口径和记录方式 |
| [测试用例与追溯](https://github.com/laiduo12345/SECourseDesign/blob/9cc63016b4c6c8a72b765e3737d292930ce450f7/docs/testing/cases.md) | [#60](https://github.com/laiduo12345/SECourseDesign/pull/60) | `docs/testing/cases.md` | 40 条用例初稿，含 13 个验收场景和 8 项非功能要求 |
| [持续集成](https://github.com/laiduo12345/SECourseDesign/blob/983f07fcc5a81f303ddf839d7ef7a22079439da3/docs/continuous-integration.md) | [#53](https://github.com/laiduo12345/SECourseDesign/pull/53) | `docs/continuous-integration.md` | 设计、契约和 PostgreSQL 的自动检查 |

## 一篇文章的三种业务结果

| 起点 | 负责构件与方法 | 成功边界 | 读者看到什么 |
| --- | --- | --- | --- |
| 作者存一篇原创复盘 | DD-01 · `saveDraft`、`publish` | 锁定本人稿件，校验资料与额度，状态、成功流水和回执同一事务提交 | 保存后仅本人可读。发布后同一编号可从板块与搜索打开 |
| 成员推荐一篇已有讨论的站外文章 | DD-02 · `accept_input`、`decideIntake` | 先查规范地址和已确认别名，再比较相似度。新稿、关联或候选只选一种结果 | 已收录时返回同一讨论入口。需复核时仅有回执，不公开第二篇 |
| 多位成员为公开帖投票 | DD-03 · `change_vote`、`reviewVote`、`decideFeature` | 同帖串行更新。合资格评价达到门槛后建立候选，批准与实际展示分别留痕 | 待复核票不计分。管理员批准后可在榜单出现，隐藏或降权后撤下 |

## 模块协作与事务

1. **身份与写入。** 浏览器通过同源入口提交请求。路由校验输入和会话，`identity.authorize` 根据当前对象、归属和板块决定权限。应用服务管理事务，仓储不自行提交。锁后重新核对状态，避免使用等待期间已失效的授权。
2. **投稿和外链。** 站内稿由 DD-01 发布，外链表单或外链稿必须进入 DD-02。同一次审核在一个事务内调用 `community.publish`，只发布发起稿或新建一个帖子。审核快照可读范围与作者的私有正文分离。订阅下载和解析在持锁之前完成。
3. **治理与展示。** `moderation.apply` 在同一事务内更新目标、决定、审计和必要的通知。涉及帖子时与 DD-03 共用帖子锁。`reading.visible_posts` 在查询、专题、榜单及旧直链上复查原帖状态。`library` 保留原帖引用，不复制正文。恢复违规隐藏的帖子只回常规状态，降权复核恢复精选则引用原批准。
4. **重试与失效。** 写入按成员、操作、目标及请求键区分。相同键换内容为冲突。重放时先核权，历史回执不能覆盖后续决定。`notifications.deliver` 按事件与接收者去重。链接返回前重查可见性，受限资源不向普通访问者暴露入口。
5. **故障顺序。** 已知回滚时不写成功回执。提交结果未知时沿用原业务键查证。多个同类对象按稳定编号加锁，冲突后从原始输入重试完整事务。外部依赖失败只影响对应任务，批次汇总从已保存的条目结果重新计算。

## 需求到测试的追溯

表中的 AT、FT、IT、QT 均能在[测试用例表](https://github.com/laiduo12345/SECourseDesign/blob/9cc63016b4c6c8a72b765e3737d292930ce450f7/docs/testing/cases.md)按编号定位。UC 对应的字段、顺序图和操作名沿用[设计矩阵](../design/traceability.md)。

| 设计项 | 需求与用例 | 协作与关键数据 | 验收及回归 |
| --- | --- | --- | --- |
| DD-01 | FR-01、04、19，NFR-02、03 · UC-01、04、19、22 | SQ-05 · `posts`、`publication_actions`、`request_receipts` | AT-06、08，FT-02，IT-01，QT-02、03 |
| DD-02 | FR-05、09、10，NFR-04、08 · UC-05、09、10、23 | SQ-01、02 · `resource_addresses`、`candidates`、`intake_records` | AT-01、02、07、10，FT-04、10，IT-02、04，QT-04、08 |
| DD-03 | FR-11～13、19、20 · UC-11～13、19、20 | SQ-03、08 · `vote_submissions`、`vote_reviews`、`featured_decisions`、`placements` | AT-03、09、11～13，FT-05、12，IT-05，QT-06 |
| 跨模块恢复与访问 | FR-06、07、14、15、17、18，NFR-07 · UC-06、07、14、15、17、18 | SQ-04、07、10 · `adoptions`、`moderation_decisions`、`knowledge_entries` | AT-04、05，FT-03、06、08、11，IT-03，QT-07 |
| DEP-01 | NFR-01～08 · UC-07、22、23 等 | 浏览器、Nginx、FastAPI、Worker、PostgreSQL 与持久卷 | DEP-T1～T4，QT-01～08 |

## 进入编码前

先按[评审单](review.md)核对设计和未决事项。通过后优先完成 I1 双账号演示，作者退出前保存草稿，再登录继续编辑，另一成员在发布前不可读、发布后可检索。后续补全推荐复核和问答。采集与治理在 I2 启用，动态资格与知识沉淀在 I3 验收。各轮范围与验收条件以[迭代计划](https://github.com/laiduo12345/SECourseDesign/blob/c29586e17c89293d294dc9f907c2937db8b488be/docs/iterations.md)与小组确认结果为准。

完整材料集成后，在仓库根目录依次执行下列检查。先按[环境说明](https://github.com/laiduo12345/SECourseDesign/blob/983f07fcc5a81f303ddf839d7ef7a22079439da3/docs/continuous-integration.md)安装依赖并准备固定镜像。

```sh
python docs/design/check_design.py
python api/verify.py
python db/verify.py
python docs/testing/check_cases.py
```

以上检查涵盖静态一致性和数据库约束。运行时授权、响应时间、恢复与实际业务演示需另交证据。

**AI 使用说明。** OpenAI Codex 辅助提取需求、起草构件规约与用例、生成图源、整理评审证据及编写校验脚本。具体采用范围、修改记录和参与比例由成员复核后据实登记。架构、接口、验收与发布决定保留给项目成员，正式评审由评审人亲自确认。
