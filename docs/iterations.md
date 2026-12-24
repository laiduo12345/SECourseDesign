# DevForum 编码与测试迭代计划

讨论稿 · 2026-12-24 · [需求基线](srs.md) · [增量范围](design/README.md) · [GitHub 里程碑](https://github.com/laiduo12345/SECourseDesign/milestones)

目标是让作者完成一篇复盘的保存、发布与检索，再接入站外资料、精选和知识沉淀。以下按北京时间排期，沿用 GitHub 的 20 条用户故事与当前负责人。日期、联调分工和版本号供小组确认。教师评审通过后开始编码，若评审或答辩日变化，组长应同时修订本表与里程碑，记录变动原因。

## 三轮交付

| 轮次和计划版本 | 计划与准备 | 编码和联调 | 测试与回顾 | 可演示的结果 |
| --- | --- | --- | --- | --- |
| [I1 基础社区与投稿](https://github.com/laiduo12345/SECourseDesign/milestone/1) · v0.1.0 | 12/25 评审、确认范围、拆任务 | 12/26–12/31 跑通投稿，1/1–1/5 补外链、问答、检索及样本 | 1/6–1/7 集成、压测、演示和回顾 | 作者私下写稿，发布后另一位读者可搜到；能推荐外链并找到已有讨论 |
| [I2 内容采集、精选与治理](https://github.com/laiduo12345/SECourseDesign/milestone/2) · v0.2.0 | 1/8 复盘 I1，备好两类源及测试角色 | 1/9–1/12 接入 worker、审核、评价、举报和通知 | 1/13–1/14 故障注入、通知计时和回顾 | 来源失败可补采，管理员审核后上榜，举报处理可追溯 |
| [I3 个性化阅读与知识库](https://github.com/laiduo12345/SECourseDesign/milestone/3) · v0.3.0 | 1/15 固定回归样本、时钟与版本 | 1/16–1/19 关注流、知识专题、动态资格与完整消息 | 1/20–1/21 全量回归、部署演练和回顾 | 读者追踪版本勘误，隐藏后所有入口一致，恢复后引用仍有效 |

12 月为 2026 年，1 月为 2027 年。I1 预计两周，I2、I3 各一周。每轮按 5 人并行安排，轮末预留两天用于交叉检查。周报、跨文章关联、第三方 API 与 AI 建议属于 E 扩展，另行排期。

### 12 月 31 日前的首个可运行版本

1. 12/25 确认 DD-01、部署边界和 AC-06。准备浏览器、同源入口、API、空库、两名成员和一个公开板块。检查 CI 的设计、契约和数据库任务。
2. 12/26–12/28 连接注册与会话、草稿保存和读取。甲保存含代码块的半篇复盘，退出再登录可继续编辑。乙知道编号仍看不到正文，搜索亦无结果。
3. 12/29–12/30 补全标题、板块及标签并发布。乙按关键词与标签找到原帖，重复提交只产生一帖。甲退出后旧会话无法继续发帖。
4. 12/31 由非实现成员从干净环境复跑。构建与测试通过、组员确认后，拟打 `v0.1.0-alpha.1`，附提交号、环境、演示步骤和已知限制。I1 余项在 1/7 正式增量前验收。首个标记与各次发布均需基于实际可运行提交。

## 故事分工与交接

| 原负责人 | 现有 Issue | 首要任务 | 后续交接 |
| --- | --- | --- | --- |
| laiduo12345 | [#5](https://github.com/laiduo12345/SECourseDesign/issues/5)、[#6](https://github.com/laiduo12345/SECourseDesign/issues/6)、[#7](https://github.com/laiduo12345/SECourseDesign/issues/7)、[#8](https://github.com/laiduo12345/SECourseDesign/issues/8) | 登录退出、私有草稿与发布，外链接收及成员复核入口 | 与 LiuHaonuo 核对地址归并与种子导入。补齐 FR-02 的资料维护，联调动态权限 |
| 22ays | [#9](https://github.com/laiduo12345/SECourseDesign/issues/9)、[#10](https://github.com/laiduo12345/SECourseDesign/issues/10)、[#11](https://github.com/laiduo12345/SECourseDesign/issues/11)、[#12](https://github.com/laiduo12345/SECourseDesign/issues/12) | 常规入口筛选与分页、固定性能样本 | I2 验证撤榜及可见性，I3 完成个人空间、关注流、知识检索与勘误 |
| LiuHaonuo | [#13](https://github.com/laiduo12345/SECourseDesign/issues/13)、[#14](https://github.com/laiduo12345/SECourseDesign/issues/14)、[#15](https://github.com/laiduo12345/SECourseDesign/issues/15)、[#16](https://github.com/laiduo12345/SECourseDesign/issues/16) | I1 协作建立种子数据和人工审核样例 | I2 负责来源、采集、候选复核与重跑，I3 汇总运营统计与恢复证据 |
| Jiu-Sui2025 | [#17](https://github.com/laiduo12345/SECourseDesign/issues/17)、[#18](https://github.com/laiduo12345/SECourseDesign/issues/18)、[#19](https://github.com/laiduo12345/SECourseDesign/issues/19)、[#20](https://github.com/laiduo12345/SECourseDesign/issues/20) | 准备评价用预设账号、边界样本与集成数据 | I2 实现候选、降权和首页，I3 实现集中评价、专题与探索位 |
| 1608472939 | [#21](https://github.com/laiduo12345/SECourseDesign/issues/21)、[#22](https://github.com/laiduo12345/SECourseDesign/issues/22)、[#23](https://github.com/laiduo12345/SECourseDesign/issues/23)、[#24](https://github.com/laiduo12345/SECourseDesign/issues/24) | 问答、改选采纳及旧回执重放 | I2 举报、版务、审计及核心通知，I3 账号处置和完整收件箱 |

I1 对账号、草稿、检索和采纳分别以 [#5](https://github.com/laiduo12345/SECourseDesign/issues/5)、[#6](https://github.com/laiduo12345/SECourseDesign/issues/6)、[#8](https://github.com/laiduo12345/SECourseDesign/issues/8)、[#9](https://github.com/laiduo12345/SECourseDesign/issues/9)、[#21](https://github.com/laiduo12345/SECourseDesign/issues/21) 为入口。[#7](https://github.com/laiduo12345/SECourseDesign/issues/7) 使用预置或独立注册满七天的合资格账号。I2 先对接 I1 的原文和回执标识，再启用订阅。I3 只有三条新故事，同时需要复测前两轮已有故事的扩展分支。跨轮工作另列子任务，保留原有故事归属。

## 验收与放行

| 轮次 | 最低验收范围 | 交付证据 |
| --- | --- | --- |
| I1 | AC-06、AC-10、AC-07 的成员分支，采纳改选与权限隔离。1 万条公开内容、1000 账号、10 板块下分别测最新和组合检索，20 并发时各自 P95 ≤ 2 秒、服务端错误率 < 1% | 两账号演示、压测原始报告、CI、Tag、未完成项 |
| I2 | AC-01、02、03、05、07 和 AC-04 的治理分支。中断补缺、单源超时隔离，回复、采纳、结案各 10 次通知均在 10 秒内可见 | 批次清单及计数、审核和通知记录、CI、Release |
| I3 | AC-04、08、09、11～13 及全部前序场景。复测 NFR-01～08，动态资格、跨入口可见性、部署恢复和移动端均留证 | 全量结果、缺陷复测、用户视角演示与部署记录、Release |

每轮任务按 Issue → 任务分支 → PR → 人工复核与 CI → 合入 dev 推进。至少一位其他成员评审，轮间交换评审对象。建议 I1 按表中顺序由下一位评审上一位，I2 轮换两位，I3 安排客户视角成员复核。合并和发布由成员批准。越权、数据丢失、重复发布或核心故事无法完成时停止发布，保留失败证据，修复后重测。仅在阶段验收后另提 dev 到 main 的发布 PR。

## 主要风险

| 触发信号 | 跟进人 | 预防与应对 | 复验 |
| --- | --- | --- | --- |
| 12/28 两个账号仍无法复用同一环境 | laiduo12345 | 先固定契约与数据库基线，集中修复登录和草稿，将非首演工作移至 I1 后段 | 两账号从空库重新演示 |
| 同一地址生成多帖，或任务计数在重领后增长 | LiuHaonuo | 先停该来源，保留输入与租约，检查唯一键和事务，按原批次补缺 | 两入口并发及提交后中断各复跑 |
| 搜索 P95 超标或隐私数据出现在结果 | 22ays | 先阻止越权发布，分别保留权限样例和执行计划。用相同样本比较查询及索引 | 复跑授权和两类性能测试 |
| 票数不一致，旧决定影响后续状态 | Jiu-Sui2025、1608472939 | 冻结测试时钟，核对同帖串行顺序、决定编号和事件键 | 重放临界投票、两次隐藏及旧采纳 |
| 里程碑延期 | 组长与对应负责人 | 拆出未通过项并记录工时、影响与补测日，先推迟扩展，保留必交范围 | 评审修订后的截止日与验收表 |

## 回顾记录

每轮在对应里程碑的回顾 Issue 或文档 PR 填写以下字段，下一轮计划会上逐项检查。未运行的项目保留为待验证。

| 轮次 | 实际版本与日期 | 完成项、延期及原因 | 测试证据与未结缺陷 | 改进动作、负责人和复查日 |
| --- | --- | --- | --- | --- |
| I1 | 待发布 | 待回顾 | 待执行 | 待确认 |
| I2 | 待发布 | 待回顾 | 待执行 | 待确认 |
| I3 | 待发布 | 待回顾 | 待执行 | 待确认 |
