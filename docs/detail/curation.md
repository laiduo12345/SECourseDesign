# DD-03　评价复核与精选展示

I2 评价、提名与精选，I3 动态资格与集中评价 · UC-11～13、19 · [ER-03 字段字典](../design/curation.md) · [评价接口](../../api/reference/04-curation.md) · [复核接口](../../api/reference/05-governance.md#op-reviewvote)

三张有效正评可以使普通帖进入候选池，只有管理员批准后才有机会在首页展示。若第三人短时间内跟投，先复核这一笔。下文把当前选择、累计有效票与最近一分钟的参与人数分开处理。

![评价服务对资格、选择、时间窗口和展示策略的调用](../../models/detail/curation.svg)

[类图源文件](../../models/detail/curation.mmd) · [SQ-03 评价复核](../../models/sequence-vote-feature.mmd) · [SQ-08 首页探索位](../../models/sequence-featured-exploration.mmd) · [评价状态图](../../models/state-value-vote.mmd) · [精选状态图](../../models/state-featured.mmd)

## 数据与职责

| 方法 | 数据与返回 | 约束 |
| --- | --- | --- |
| `Eligibility.snapshot(actor, t)` | 在操作时读取注册时间、处置和贡献，保存 personal、regular 或 trusted | 禁言、封禁直接拒绝。新号或限流中只留个人选择。满 7×24 小时且本人至少一篇公开贡献获三名合资格成员有效正评才可提名 |
| `VoteStore.current(post, actor)` | `vote_submissions` 中未结束的当前行 | `uq_live_vote` 防止同一人同帖两个当前选择。改向、撤回先关闭旧行并记 `ended_at` |
| `VoteWindow.members(post, sign, t)` | 同一帖子同一方向的成员集合 | 只收未结束、合资格、状态为 effective 或 pending 且受理时间在 `(t−60 秒, t]` 的选择 |
| `CurationService.reviewVote(id, verdict)` | 锁定对应帖子，按具体提交号写 `vote_reviews` | 仅管理员可复核待审票。只有当前待复核票可改变计数，每次提交只允许一份决定 |
| `FeaturePolicy.reconcile(post, totals)` | 从未结束且 effective 的记录分方向重算总数 | 历史有效票不因离开窗口而失效。屏蔽偏好和个人收藏均不计票 |

## I2 读取约定

[评价与精选样例](../testing/i2/130/README.md)约定当前选择由 `myVote.direction` 回读。个人票保留方向，未投或撤回时不选中。展示时区分本人的选择和全站有效计数。

管理员批准前提示 `reason` 将公开。精选摘要用 `featureReason` 展示有效批准理由。恢复精选引用原 `approval_id`，不能回退到投稿理由或内部处置文字。历史批准依据缺失时省略理由并保留可见帖子。

## 同一帖子的写入顺序

应用服务在一个事务里拿到帖子行锁，复验可见性、操作权限与处置状态。以锁后数据库时间和提交编号确定先后顺序，禁止用浏览器时间或事务开始时间判断窗口。读写回执遵循 [API 幂等约定](../../api/README.md)。

```text
change_vote(post, actor, action, key)
  if request seen, verify payload and return the original receipt
  old = current unended choice
  if withdrawing without old, return status none
  if direction unchanged, reuse submissionId and acceptedAt
  t = clock after locking
  if old exists, close it with inactive and ended_at = t
  if action is not withdraw
      tier = snapshot(actor, t)
      if tier is personal, status = personal
      else if concentration check enabled (I3, AC-11/12) and size(members(post, action, t) ∪ {actor}) >= 3
          status = pending
      else status = effective
      append a new submission with tier, t, direction and status
  reconcile using all current effective votes
  persist result reference, commit and return VoteResult
```

同向重试即使用新键也保留原提交时间，记录该键对应的回执。改向先移出原方向，再判定新方向。撤回只关闭旧选择。投票、候选、降权、事件和回执任一写入失败时整体回滚。

### 为什么第 59 秒和第 60 秒不同

I2 以 AC-03 验证基础评价与候选，I3 启用集中评价检查。以下两组分别从空帖开始，甲乙丙均合资格。甲在第 0 秒、乙在第 20 秒正评。

| 丙受理时刻 | 窗口内成员（含丙） | 丙的状态 | 有效正评 | 待审 | 候选 |
| --- | --- | --- | ---: | ---: | ---: |
| 第 59 秒 | 甲、乙、丙 | pending | 2 | 1 | 0 |
| 第 60 秒 | 乙、丙 | effective | 3 | 0 | 1 |

第 60 秒时甲的票仍计分。对第一组继续推进时间，丙不会自动转正。确认后增为 3 票，剔除后仍为 2 票。剔除行保留 excluded 回执，不再参与窗口。撤回或改向后复核旧提交，只返回旧状态，不影响新选择。复核与改向竞争时取得同一帖锁后重查提交，重复复核读取原决定。

## 候选、降权与榜单

1. 对可公开的帖子，三名有效正评、合资格提名或管理员遴选可建立候选。`uq_open_feature` 保证每帖至多一个开放候选。管理员裁定前重查资格、可见性和提名依据。失去唯一依据时不得自动入选。
2. 三名有效低评触发降权，撤下当前展示并进入内容复核。正负条件同时满足时优先降权，未解除前不得通过候选。裁定通过或退回写 `featured_decisions` 并保留理由。恢复原精选引用原批准记录，沿用原入选时间。违规隐藏后的恢复仅回到常规、未置顶状态。
3. `FeaturePolicy.rank(day)` 只查询已批准且仍公开的条目。依次按有效正评、高信誉正评（I3 启用）、更新时间和帖子号倒序。上海时区首榜需给近 24 小时内入选且从未展示的合格帖至少一席。先预留探索位再去重补齐常规位。
4. 同一 `publish_key` 重试复用原榜单。写 `featured_lists` 和 `placements` 前复查状态，按帖号升序锁定涉及的帖子。历史位置保留，读取时再次过滤降权和不可见帖子。入选通知按事件与接收者去重。
5. 读者的“不感兴趣”只影响本人精选和关注流，在计算总数和分页前过滤。撤销时仅删除偏好，帖子仍须符合当前展示条件。普通检索、原帖讨论和有效票数保持不变。

I2 的[榜单发布命令](../../backend/README.md#发布精选榜单)与[固定时钟、两账号及降权复核验证](../testing/i2/143/README.md)可用于联调。

## 复测入口

- **AC-03、09**。比较受限、未满七天、恰满七天及高信誉账号，分别检查个人选择、有效票、提名资格与候选数。
- **AC-11、12**。以上两组独立运行，乙重试、丙复核重试均不新增选择。将方向对换、混入相反方向验证分开计数。
- **AC-13**。已精选帖的第三张低评待审。过窗后分别确认、剔除、撤回再确认旧票。只有第一组撤榜并进入内容复核。
