# DevForum 编码与测试迭代计划

讨论稿 · [需求基线](srs.md) · [增量范围](design/README.md) · [GitHub 里程碑](https://github.com/laiduo12345/SECourseDesign/milestones)

目标是让作者完成一篇复盘的保存、发布与检索，再接入站外资料、精选和知识沉淀。沿用 GitHub 上的 20 条用户故事与当前负责人。三个里程碑均不设置截止日期。教师评审通过后开始编码，各轮按验收结果推进。联调分工和版本号供小组确认。

## 三轮交付

| 轮次和计划版本 | 计划与准备 | 编码和联调 | 测试与回顾 | 可演示的结果 |
| --- | --- | --- | --- | --- |
| [I1 基础社区与投稿](https://github.com/laiduo12345/SECourseDesign/milestone/1) · v0.1.0 | 评审、确认范围、拆任务 | 跑通投稿，再补外链、问答、检索及样本 | 集成、压测、演示和回顾 | 作者私下写稿，发布后另一位读者可搜到，能推荐外链并找到已有讨论 |
| [I2 内容采集、精选与治理](https://github.com/laiduo12345/SECourseDesign/milestone/2) · v0.2.0 | 复盘 I1，备好两类源及测试角色 | 接入 worker、审核、评价、举报和通知 | 故障注入、通知计时和回顾 | 来源失败可补采，管理员审核后上榜，举报处理可追溯 |
| [I3 个性化阅读与知识库](https://github.com/laiduo12345/SECourseDesign/milestone/3) · v0.3.0 | 固定回归样本、时钟与版本 | 关注流、知识专题、动态资格与完整消息 | 全量回归、部署演练和回顾 | 读者追踪版本勘误，隐藏后所有入口一致，恢复后引用仍有效 |

每轮按 5 人并行安排，验收前进行交叉检查。周报、跨文章关联、第三方 API 与 AI 建议属于 E 扩展，另行排期。

### 首个可运行版本

1. 确认 DD-01、部署边界和 AC-06。准备浏览器、同源入口、API、空库、两个独立的成员会话和一个公开板块。检查 CI 的设计、契约和数据库任务。
2. 连接注册与会话、草稿保存和读取。甲保存含代码块的半篇复盘，退出再登录可继续编辑。乙知道编号仍看不到正文，搜索亦无结果。
3. 补全标题、板块及标签并发布。乙按关键词与标签找到原帖，重复提交只产生一帖。甲退出后旧会话无法继续发帖。
4. 在 360 和 1280 像素宽度下分别从空库执行上述流程，重启数据库并重建应用容器，核对重登后读回的私稿。以[可复现的本机实测记录](testing/i1/72/README.md)验收 [#72](https://github.com/laiduo12345/SECourseDesign/issues/72)，保留提交号、镜像、样本、CI 结果、演示步骤、截图和已知限制。
5. 首演只准备 `v0.1.0-alpha.1` 候选说明。构建与测试通过、组员确认后另行决定是否打标签。I1 的其余任务在正式发布该增量前验收。首个标记与各次发布均需基于实际可运行提交。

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

任务分支通过 PR 合入 `dev`，作者记录验证结果并检查 CI，合入 `dev` 无需 GitHub Review 或批准。联调与验收时交叉复核，轮间交换结对或评审对象。每轮保留测试结果、缺陷与回顾。越权、数据丢失、重复发布或核心故事无法完成时暂停发布，修复后按原场景复测。阶段验收后再提 `dev` 到 `main` 的发布 PR，由至少一位其他成员 Review 并批准，详见[协作规范](project-operation-rules.md)。

## 主要风险

| 触发信号 | 跟进人 | 预防与应对 | 复验 |
| --- | --- | --- | --- |
| 联调时两个账号无法复用同一环境 | laiduo12345 | 先固定契约与数据库基线，集中修复登录和草稿，将非首演工作移至 I1 后段 | 两账号从空库重新演示 |
| 同一地址生成多帖，或任务计数在重领后增长 | LiuHaonuo | 先停该来源，保留输入与租约，检查唯一键和事务，按原批次补缺 | 两入口并发及提交后中断各复跑 |
| 搜索 P95 超标或隐私数据出现在结果 | 22ays | 先阻止越权发布，分别保留权限样例和执行计划。用相同样本比较查询及索引 | 复跑授权和两类性能测试 |
| 票数不一致，旧决定影响后续状态 | Jiu-Sui2025、1608472939 | 冻结测试时钟，核对同帖串行顺序、决定编号和事件键 | 重放临界投票、两次隐藏及旧采纳 |
| 里程碑验收未通过 | 组长与对应负责人 | 拆出未通过项并记录工时、影响与补测安排，先推迟扩展，保留必交范围 | 复核修复结果与验收表 |

## 回顾记录

每轮在对应里程碑的回顾 Issue 或文档 PR 填写以下字段，下一轮计划会上逐项检查。未运行的项目保留为待验证。

| 轮次 | 实际版本与日期 | 完成项、未完成项及原因 | 测试证据与未结缺陷 | 改进动作、负责人和复查日 |
| --- | --- | --- | --- | --- |
| I1 | 待发布 | 待回顾 | 待执行 | 待确认 |
| I2 | 待发布 | 待回顾 | 待执行 | 待确认 |
| I3 | 待发布 | 待回顾 | 待执行 | 待确认 |
