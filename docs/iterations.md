# 迭代计划与回顾

[需求基线](srs.md) · [里程碑](https://github.com/laiduo12345/SECourseDesign/milestones) · [测试计划](testing/README.md) · [验收追溯](testing/story-acceptance.md)

项目按可演示的用户流程分三轮交付。从写稿、发布到检索构成第一条完整路径。采集、精选和治理共用原帖与权限规则，个人阅读与知识库再复用这些数据。周报、跨文章关联、第三方 API 与 AI 建议属于可选扩展。

## 三轮交付

| 轮次和计划版本 | 计划与准备 | 编码和联调 | 测试与回顾 | 可演示的结果 |
| --- | --- | --- | --- | --- |
| [I1 基础社区与投稿](https://github.com/laiduo12345/SECourseDesign/milestone/1) · v0.1.0 | 评审、确认范围、拆任务 | 跑通投稿，再补外链、问答、检索及样本 | 集成、压测、演示和回顾 | 作者私下写稿，发布后另一位读者可搜到，能推荐外链并找到已有讨论 |
| [I2 内容采集、精选与治理](https://github.com/laiduo12345/SECourseDesign/milestone/2) · v0.2.0 | 复盘 I1，备好两类源及测试角色 | 接入 worker、审核、评价、举报和通知 | 故障注入、通知计时和回顾 | 来源失败可补采，管理员审核后上榜，举报处理可追溯 |
| [I3 个性化阅读与知识库](https://github.com/laiduo12345/SECourseDesign/milestone/3) · v0.3.0 | 固定回归样本、时钟与版本 | 关注流、知识专题、动态资格与完整消息 | 全量回归、部署演练和回顾 | 读者追踪版本勘误，隐藏后所有入口一致，恢复后引用仍有效 |

## 分工与协作

| 负责人 | 用户故事 | 职责 |
| --- | --- | --- |
| laiduo12345 | [#5](https://github.com/laiduo12345/SECourseDesign/issues/5)、[#6](https://github.com/laiduo12345/SECourseDesign/issues/6)、[#7](https://github.com/laiduo12345/SECourseDesign/issues/7)、[#8](https://github.com/laiduo12345/SECourseDesign/issues/8) | 账号、草稿与发布、外链推荐及回执 |
| 22ays | [#9](https://github.com/laiduo12345/SECourseDesign/issues/9)、[#10](https://github.com/laiduo12345/SECourseDesign/issues/10)、[#11](https://github.com/laiduo12345/SECourseDesign/issues/11)、[#12](https://github.com/laiduo12345/SECourseDesign/issues/12) | 阅读检索、性能、个人空间及版本勘误 |
| LiuHaonuo | [#13](https://github.com/laiduo12345/SECourseDesign/issues/13)、[#14](https://github.com/laiduo12345/SECourseDesign/issues/14)、[#15](https://github.com/laiduo12345/SECourseDesign/issues/15)、[#16](https://github.com/laiduo12345/SECourseDesign/issues/16) | 种子、来源管理、采集审核与故障恢复 |
| Jiu-Sui2025 | [#17](https://github.com/laiduo12345/SECourseDesign/issues/17)、[#18](https://github.com/laiduo12345/SECourseDesign/issues/18)、[#19](https://github.com/laiduo12345/SECourseDesign/issues/19)、[#20](https://github.com/laiduo12345/SECourseDesign/issues/20) | 评价、精选、降权和专题 |
| 1608472939 | [#21](https://github.com/laiduo12345/SECourseDesign/issues/21)、[#22](https://github.com/laiduo12345/SECourseDesign/issues/22)、[#23](https://github.com/laiduo12345/SECourseDesign/issues/23)、[#24](https://github.com/laiduo12345/SECourseDesign/issues/24) | 问答、举报、版务及通知 |

## 验收与放行

| 轮次 | 最低验收范围 | 交付证据 |
| --- | --- | --- |
| I1 | AC-06、AC-10、AC-07 的成员分支，采纳改选与权限隔离。1 万条公开内容、1000 账号、10 板块下分别测最新和组合检索，20 并发时各自 P95 ≤ 2 秒、服务端错误率 < 1% | 两账号演示、压测原始报告、CI、Tag、未完成项 |
| I2 | AC-01、02、03、05、07 和 AC-04 的治理分支。中断补缺、单源超时隔离，回复、采纳、结案各 10 次通知均在 10 秒内可见 | 批次清单及计数、审核和通知记录、CI、Release |
| I3 | AC-04、08、09、11～13 及全部前序场景。复测 NFR-01～08，动态资格、跨入口可见性、部署恢复和移动端均留证 | 全量结果、缺陷复测、用户视角演示与部署记录、Release |

首个可运行版本以[双账号空库演示](testing/i1/72/README.md)验证保存、隔离、重启恢复、发布重试和检索。首演范围与整轮验收分开。按实际可运行提交打 Tag，各增量按[协作规范](project-operation-rules.md)评审发布。

## 主要风险

| 触发信号 | 跟进人 | 预防与应对 | 复验 |
| --- | --- | --- | --- |
| 联调时两个账号无法复用同一环境 | laiduo12345 | 先固定契约与数据库基线，集中修复登录和草稿，将非首演工作移至 I1 后段 | 两账号从空库重新演示 |
| 同一地址生成多帖，或任务计数在重领后增长 | LiuHaonuo | 先停该来源，保留输入与租约，检查唯一键和事务，按原批次补缺 | 两入口并发及提交后中断各复跑 |
| 搜索 P95 超标或隐私数据出现在结果 | 22ays | 先阻止越权发布，分别保留权限样例和执行计划。用相同样本比较查询及索引 | 复跑授权和两类性能测试 |
| 票数不一致，旧决定影响后续状态 | Jiu-Sui2025、1608472939 | 冻结测试时钟，核对同帖串行顺序、决定编号和事件键 | 重放临界投票、两次隐藏及旧采纳 |
| 里程碑验收未通过 | 组长与对应负责人 | 拆出未通过项并记录工时、影响与补测安排，先推迟扩展，保留必交范围 | 复核修复结果与验收表 |

## 迭代回顾

每轮由负责人对照里程碑复核目标、差异原因、测试证据和改进效果。轮间交换结对或评审对象。

### I1 基础社区与投稿

本轮 [7 条故事与 21 项任务](https://github.com/laiduo12345/SECourseDesign/milestone/1)均已关闭。以 [`e1ade73`](https://github.com/laiduo12345/SECourseDesign/commit/e1ade739028741b57d0a5f12024ae193ce54817f) 复验投稿、检索、外链和问答。详见[最终验收和原始记录](testing/i1/final/README.md)及[版本变更](../CHANGELOG.md)。发布 PR 的人工批准、合并和版本标签另行记录。

| 计划与实际差异 | 调整与验证 | 下一轮行动 |
| --- | --- | --- |
| 首演时的最小样本不便展示翻页及多角色操作 | [#114](https://github.com/laiduo12345/SECourseDesign/issues/114) 提供 20 账号、60 篇公开帖的独立演示库。继续用空库核对私稿隔离，用演示库核对采纳和裁定。 | I2 对采集中断、补缺和通知分别保留可重复初始化的样本。 |
| [#116](https://github.com/laiduo12345/SECourseDesign/issues/116) 改用页码翻页，旧 QT-01 未覆盖新增的可见总数查询 | 对两组请求显式传页码和条数，校验第一页内容及可见总数。浏览器同时复验返回焦点和筛选重置。 | 变更查询参数或索引时，逐项对照浏览器请求和压测脚本。 |
| 举报、治理和通知随 [#103](https://github.com/laiduo12345/SECourseDesign/pull/103) 提前集成 | 单列[已有实测](testing/story-acceptance.md#治理与通知)。I1 放行仍按本轮七条故事核对。 | I2 补验来源采集、故障隔离、精选与通知全链路。 |

- **发布冲突。** 多窗口编辑时，旧窗口可能发布未经确认的新稿。[#106](https://github.com/laiduo12345/SECourseDesign/pull/106) 让发布请求携带草稿版本，冲突返回 409。核对[私稿与发布测试](testing/story-acceptance.md#us-02)时同时检查版本冲突与同键重试。
- **回执恢复。** 响应丢失或页面重载后，推荐人需要找回处理结果。[#109](https://github.com/laiduo12345/SECourseDesign/pull/109) 增加本人及按稿件查询的入口，[#111](https://github.com/laiduo12345/SECourseDesign/pull/111) 覆盖审核裁定与重复提交。后续跨入口测试应同时核对[发帖数、回执与私稿隔离](testing/story-acceptance.md#us-03)。
- **恢复验证。** [双账号演示](testing/i1/72/README.md)使用同一数据卷重建应用。数据卷丢失时的备份恢复由 [DEP-T4](detail/deployment.md#部署验收与证据) 单独验证。
