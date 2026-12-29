# DD-01　从私有草稿到公开帖子

I1 · [UC-04 投稿](../requirements-traceability-v1.md#uc-04) · [UC-22 权限隔离](../requirements-traceability-v1.md#uc-22) · [ER-01](../design/community.md) · [内容接口](../../api/reference/02-community.md)

作者可以先存一段代码，退出后继续编辑。发布成功时沿用原稿编号，板块与搜索才能读取它。服务端须同时保证两件事。另一位成员即使知道编号也无法读取或改变草稿。作者在网络超时后重试，也只产生一条发布记录。

![投稿应用服务与权限、额度、稿件和回执四个协作者](../../models/detail/community.svg)

[内部类图源文件](../../models/detail/community.mmd) · [SQ-05 身份与发布顺序](../../models/sequence-auth-publish.mmd) · [ST-01 帖子状态](../../models/state-post-publication.mmd)

## 方法与数据

类图采用进程内领域对象。路由把内部 Draft、Post 投影成 OpenAPI 的 DraftResult、PublishResult，禁止直接序列化数据库行。`actor` 来自服务端会话，忽略客户端自称的作者和角色。

| 入口 | 应用服务与参数 | 读取及写入 |
| --- | --- | --- |
| `saveDraft` | `PostingService.saveDraft(actor, input, key)` | 输入至少含稿件类型。创建 `posts` 私有行，外链补充字段写 `external_drafts`，标签经 `post_tags` 关联。允许暂缺标题或板块 |
| `drafts`、`draft` | 按会话成员和归属查询 | 不向其他成员返回正文、标签、附件信息或是否存在。管理审核只取送审快照 |
| `replaceDraft`、`removeDraft` | 锁定本人稿件，复查状态和版本后整稿替换或删除 | 仅 `draft` 可改。送审中不得借编辑更新快照，已发布内容另走 `editPost` |
| `publish` | `PostingService.publish(actor, id, version, key)` | 站内稿由 draft 转为 public。外链通过 `recommend` 进入查重流程，禁止从站内发布入口绕过审核 |
| `community.publish` | 同一事务内接收作者或任务、板块与已确认原文版本 | 由外链构件调用，验证来源和版本后写公开帖，禁止自开事务或重复扣额度 |

- Draft 持有稿号、作者号、类型、标题、板块、Markdown、标签集合与状态。外链草稿另存原地址、来源和推荐理由。Markdown 在展示时做安全过滤，保留代码块。
- Scope 取 `(member_id, operation, target_key, request_key)`。创建时目标为固定集合标识，发布时为稿号。`request_receipts` 保存规范请求摘要和结果引用，写响应前再次检查结果的可见性。
- Limit 返回是否允许、拒绝原因和最早重试时刻。`publication_actions` 记录成功动作的成员、稳定动作键、类型、正文摘要和发生时间。动作键包含操作与目标，避免不同稿件复用请求键时冲突。

## 草稿版本与重试

创建、详情、列表项和保存结果都包含独立整数 `version`。创建时为 1。整稿替换、删除和站内发布用 `X-Draft-Version` 传回读到的版本。写入先锁成员，需要稿号时再锁本人稿件，锁后复验会话、操作权限和归属。非作者与不存在的稿号均返回 `404`。

请求摘要包含提交版本及规范化内容。原键同请求先取回执，再决定是否需要执行新写入。例如第 3 版成功保存为第 4 版后，重试原请求仍取得第 4 版回执。另一个窗口用新键保存或删除第 3 版会收到 `409 DRAFT_VERSION_CONFLICT`。缺失或无效版本返回 `422`。

新写入仅允许 `draft`。整稿替换时清除已移除的标签关联和外链字段，删除时标记 `deleted`，保留审核引用和重放所需的稿号。正文、关联、版本递增和成功回执一并提交，发生故障一起回滚。删除重放仍返回 `204`。保存与删除均不增加发布流水。

## 已发布帖子的作者操作

仅作者能通过 `editPost`、`deletePost` 操作自己的公开帖。服务端依次锁定成员和本人帖子，再复验会话与账号限制。非作者或不存在的帖子返回 `404`。普通作者可在原板块修订。转移时要求作者为管理员，或同时具有版主角色和原板块、目标板块的管辖权。锁帖限制新回复，作者修订不改变锁帖状态。

详情的 `version` 来自独立的 `post_version`，初始为 1。修订和删除须携带 `X-Post-Version`。幂等摘要包括版本及规范化内容，原请求先查回执。换版本或内容复用原键返回 `409 IDEMPOTENCY_CONFLICT`。新请求遇到已删除帖子返回 `404`，遇到其他非公开状态返回 `409 POST_STATE_CONFLICT`，版本不一致返回 `409 POST_VERSION_CONFLICT`。缺少或非法版本返回 `422`。

修订原子更新标题、正文、标签、板块、修改时间和版本，保留作者、原帖编号、发布时间与外链原文身份。响应头返回本次修订后的版本。删除将状态置为 `deleted`，清除置顶与精选状态，递增版本，并在审计表记录操作者、帖子编号和前后状态。同键重试仍返回 `204`。两种操作都与回执一起提交，均不新增发布流水。

## 发布时的调用顺序

路由校验来源和防伪令牌。应用服务开启事务，先锁定成员以串行处理此人的发帖和回复，再锁定稿件。所有计入同一额度的写入口必须使用相同规则。锁后复验有效会话与归属，避免排队期间状态变化。

```text
publish(actor, draftId, version, key)
  lock member, then load and lock the owned post
  require current session, ownership and posting permission
  if scope already has a receipt
      reject a different request digest, otherwise return authorized result
  require state = draft and kind in {article, discussion, question}
  require locked draft_version = version, otherwise return 409 DRAFT_VERSION_CONFLICT
  validate title, board and required body for this kind
  t = database clock after locking
  limit = quota.check(actor, body, t)
  if blocked, abort and return reason and retry time when available
  change the same post to public, set published_at and updated_at
  record one successful action and one result reference
  commit and return PublishResult
```

发布的请求摘要包含草稿版本。锁定稿件后，先查询回执，再检查状态及版本。第一次提交已把稿件转为 public，重放同一请求时仍应取得原结果。不同请求键竞争同一草稿，后到者看到已公开状态后返回冲突。若事务中途出错，稿件、额度流水与成功回执一起回滚。客户端未收到响应时保留原请求键，修改内容后重新提交需换键。

## 额度与例外

I1 先用预设账号验证基础权限，I3 按 UC-19 启用动态判断。禁言或封禁优先拒绝。生效限流或注册未满 7×24 小时的成员，在 `(t−10 分钟, t]` 统计 post、comment、answer 的成功流水。达到三次时，取最近三次中最早一次加 10 分钟。以数据库受理时间计，恰在左端点的动作退出窗口。重复正文按 FR-19 拦截，摘要只用于筛选，具体相同文本的比对范围须在规则评审中确认。

| 条件 | 结果 | 数据检查 |
| --- | --- | --- |
| 未登录或会话已退出 | 401 | 未产生新帖和成功回执 |
| 非作者访问私有稿 | 按接口隐藏资源或拒绝授权 | 无正文泄露，原值不变 |
| 标题、板块或对应内容缺失 | 422，定位待补字段 | 保留草稿，不扣额度 |
| 同一键换正文或状态冲突 | 409 | 不覆盖之前的结果 |
| 滚动额度已满 | 429，提示下次可提交时刻 | 拒绝与保存均不记成功动作 |

## 复测样例

1. **AC-06**。匿名尝试发布，注册、重复注册、登录、退出，再以旧会话发帖。仅新增一个账号，两次发帖均失败。
2. **隐私与并发**。甲保存含独特词的草稿，乙搜索并按编号访问、修改，均不得取得正文。甲重新登录，确认代码块完整。并发发送两次同键发布，公开帖与成功动作各一条。
3. **AC-08**。同一新号在 10:00、10:01 发帖，10:02 回复，10:03 的新回复被拒。10:10 再试成功。另以受限账号独立重复，内容均不同。
4. **故障注入**。在更新帖子后、记流水前模拟异常。新事务读到原私有稿，重试成功后才能在板块和搜索看到它。
