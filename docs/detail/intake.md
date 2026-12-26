# DD-02　外链归并、候选审核与故障恢复

I1 成员推荐及种子导入，I2 订阅采集 · UC-05、09、10、23 · [ER-02 字段字典](../design/intake.md) · [推荐接口](../../api/reference/02-community.md#op-recommend) · [审核与采集接口](../../api/reference/03-intake.md)

同一篇文章可以有多份输入回执，但只能有一个公开讨论帖。审核员需要看到当时送审的资料，投稿人只能从回执进入当前有权阅读的原帖。

![外链应用服务与地址、相似度、存储和社区发布接口](../../models/detail/intake.svg)

[类图源文件](../../models/detail/intake.mmd) · [SQ-01 推荐与复核](../../models/sequence-external-recommendation.mmd) · [SQ-02 批次恢复](../../models/sequence-collection-recovery.mmd) · [ST-02 候选状态](../../models/state-intake-candidate.mmd)

## 调用边界

| 方法 | 输入与输出 | 写入责任 |
| --- | --- | --- |
| `IntakeService.accept_input(source, key, item)` | source 为成员、种子批次或采集任务三者之一。item 携带原地址、标题、原文摘要、来源及分类，成员另须推荐理由。返回 Receipt | 按主体与输入键查 `intake_records`，记录提交快照、首次结果与当前结果 |
| `URLPolicy.normalize(raw)` | 绝对 HTTP(S) 地址 → 规范地址 | 纯函数，不访问网络。保留原始值作为输入证据 |
| `Similarity.compare(left, right)` | 两份标题与可选摘要 → 交集数、并集数和是否送审 | 记录匹配对象和依据。推荐理由不参与比较 |
| `IntakeService.completeCandidate(id, patch)` | 补齐元数据 → 当前候选 | 重新走规范地址检查，命中另一待审项时迁移回执与稿件关联，标记旧候选 merged |
| `IntakeService.decideIntake(id, verdict)` | 候选号、决定及理由 → 更新后的回执 | 复核权限和当前状态，联动原文、送审稿、审核决定、审计和回执 |

成员输入先检查会话、外链权限、板块与本人草稿。缺字段返回 422，重复键携带不同内容返回 409。种子记录理由。采集器在事务外校验获准地址、访问来源并解析条目，缺链接的采集候选只能补全或退回。

## 从地址到发布结果

1. `https://Example.org/A?id=7&utm_source=feed#demo` 规范化为 `https://example.org/A?id=7`。仅协议和主机转小写，移除锚点及 `utm_*`，保留路径大小写和业务参数。`/a` 或 `id=8` 仍是不同地址。
2. 本次输入已存在时返回同一回执引用。否则对 `resource_addresses.normalized_url` 尝试插入，冲突时在下一条语句锁住已有行并重读归属。持锁后再次检查输入键。成员并发操作先锁成员，涉及多个地址时按规范地址排序。关联候选与稿件前按编号加锁并复验，若预读归属已变则回滚重试。
3. 已归属主地址或别名时返回 linked。隐藏、下架或已删除的原帖继续占用地址，回执省略不可读的 `postId`。同源更新按指纹追加 `resource_versions`，保持已公开版本引用，直到审核允许切换。
4. 已有待审候选则挂接本次输入。全新地址比较候选资料与已有原文。不同地址并发首次入库时，建议以可串行化事务覆盖相似性查询与发布，序列化冲突回滚后用同一输入键重算。仅地址唯一约束无法保证两次跨地址扫描彼此可见。
5. 需复核时写候选、匹配依据及送审快照，原外链草稿转 pending。其余合规条目建立原文、主地址和版本，调用 `community.publish`。原文、公开帖、输入回执和审计使用同一事务。

```text
compare(a, b)
  useSummary = both original summaries are present
  x, y = title plus summary when useSummary, otherwise title only
  lowercase English letters and remove whitespace and punctuation from both
  if min(length(x), length(y)) < 2
      return match only when x is nonempty and x equals y
  A, B = distinct adjacent character pairs of x and y
  return 5 × size(intersection(A,B)) >= 4 × size(union(A,B))
```

任一已有条目命中即送人审。即使没有命中，新源、人工策略源或资料存疑也应送审。单次比较对两段文本总长度为线性开销。首版逐条比对，记录候选量和耗时。后续索引须用全量比对结果验证召回率。

## 审核状态与批次恢复

| 审核路径 | 回执与稿件 | 必须保持的约束 |
| --- | --- | --- |
| 确认重复 link | 新地址成为已有原文的别名，回执转 linked，所有送审稿退回私有 | 原帖不变，不重复发帖 |
| 确认独立 approve | 只发布发起稿，或新建一个公开帖。其他稿件回到私有，回执指向同一原文 | 复查链接、来源启用状态、资料与发布条件，失败保持待审 |
| 退回 return | 保存理由，回执转 returned，草稿回私有 | 保留快照及原始输入 |
| 同一决定重试 | 复用 `intake_decisions` 的已提交决定 | 每个候选一份有效决定。批量审核按项提交，逐项返回结果 |

Worker 领取租约并提交，读取订阅后固化 `harvest_items` 清单。每项独立事务，按 `(run_id, input_key)` 复用结果。中断后重领原批次，只处理缺失项。以 `initial_outcome` 重算批次统计，人工审核仅修改 `outcome`。源超时最多自动重试三次，耗尽标记失败并允许人工重跑，不影响其他源。

## 复测样例

- **AC-10**。分别从同一基线 ABCDE 出发。ABCDEF 的交并比为 4/5，必须送审。ABCDEFG 为 4/6，其余条件合规时常规发布。另测空串、单字符及重复片段。
- **AC-01、AC-07**。两个入口竞争同一地址时应有两份输入、一个原帖。两个不同地址与既有原文同标题时，成员与可信源均先待审。分别执行关联、批准并重试，公开总数只增加一篇。
- **UC-23**。条目提交后、任务确认前停止 worker，重领后比对原始清单、回执数、公开帖数及首次统计。停用来源后批准其待审项应失败。
