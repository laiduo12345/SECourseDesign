# DevForum 接口总览

[OpenAPI 3.1 契约](openapi.yaml) · [需求规格](../docs/srs.md) · [需求与用例](../docs/requirements-traceability-v1.md)

前端通过同源 `/api/v1` 访问社区与管理功能。下表按业务分类列出 I1 至 I3 的 HTTP 接口。分类手册包含访问条件、请求头、参数、成功响应和错误示例。模块内部调用及外部订阅在文末单列。

[I2 联调说明与复位步骤](../docs/testing/i2/130/README.md) · [来源样例](examples/i2/sources.json) · [批次与审核](examples/i2/intake.json) · [评价](examples/i2/votes.json) · [精选](examples/i2/featured.json)

## 分类导航

<!-- categories -->

共有 **7 类、77 个 HTTP 操作**，分布在 60 条路径上。选择分类查看详细手册，或从下方操作索引直接跳到一个接口。

| 分类手册 | 操作数 | 常用操作 |
| --- | --- | --- |
| [身份与个人空间](reference/01-identity.md) | 14 | 会话与防伪令牌、登录、退出等 |
| [内容与讨论](reference/02-community.md) | 19 | 组合检索、查看原帖、编辑已发布内容等 |
| [采集与审核](reference/03-intake.md) | 14 | 裁定待发布候选、恢复原采集批次、建议内容源等 |
| [评价与精选](reference/04-curation.md) | 7 | 评价、改向或撤回、精选与降权复核、不感兴趣等 |
| [社区治理](reference/05-governance.md) | 10 | 复核具体票、举报帖子或回复、核实队列等 |
| [通知与运营](reference/06-notifications.md) | 5 | 本人收件箱、已读与归档、发系统公告等 |
| [知识库](reference/07-library.md) | 8 | 专题目录、创建专题、编辑专题等 |

<!-- /categories -->

## 协议和错误

### 地址与数据格式

- 请求路径以 `/api/v1` 开头。JSON 字段使用 camelCase，大整数 ID 以十进制字符串传输，题内答案序号为正整数。时间使用带时区的 RFC 3339 字符串。
- 列表按筛选条件和稳定顺序分页。将 `nextCursor` 原样传给下一次查询的 `cursor`。改变筛选或排序时从第一页开始。
- 手册中的域名、凭据、时间和编号均为示例。写请求由同源页面发出，示例省略浏览器自动附加的来源信息。

### 会话与权限

1. [获取会话](reference/01-identity.md#op-session) 可取得防伪令牌。所有写请求校验来源及 `X-CSRF-Token`。
2. [登录](reference/01-identity.md#op-login) 成功后使用新令牌，浏览器用安全 Cookie `df_session` 传递随机会话标识。服务端只保存会话令牌摘要，[退出](reference/01-identity.md#op-logout) 时立即撤销。
3. 服务端分步检查身份、角色、对象归属和板块授权。草稿、关注、历史、收藏与通知仅本人可查，后台审核读取送审快照。版主只处理管辖板块的授权动作。精选、下架、删除等管理裁定由管理员执行。

### 重试和幂等性

除注册、登录、退出外，写请求需要 `Idempotency-Key`。服务端按主体、操作名、目标和请求键绑定请求摘要与结果引用。同一请求重放返回原动作结果或同一回执引用，不重复执行。同一操作复用原键提交不同内容时返回 409。

重放时仍需检查权限。采纳答案还校验题内键与答案的绑定。批量审核逐项提交，单项拒绝不回滚其他项。恢复操作须引用同一对象当前生效的原决定，已删除对象不允许恢复。

草稿的[整稿替换](reference/02-community.md#op-replacedraft)、[删除](reference/02-community.md#op-removedraft)和[站内发布](reference/02-community.md#op-publish)还需通过 `X-Draft-Version` 传回读取时的整数版本。超时重试沿用原版本和请求键。收到 `409 DRAFT_VERSION_CONFLICT` 时，保留本地编辑内容并重读草稿，用户确认后用新键提交。

已发布帖子的[修订](reference/02-community.md#op-editpost)和[删除](reference/02-community.md#op-deletepost)通过 `X-Post-Version` 传回[详情](reference/02-community.md#op-readpost)中的 `version`。修订成功后，响应头 `X-Post-Version` 给出本次产生的版本。超时重试沿用原请求键、版本和内容。收到 `409 POST_VERSION_CONFLICT` 时保留输入并重读，重新确认修订或删除后再用新键提交。

例如，帖子先被决定 H1 隐藏，经 R1 恢复，又被 H2 隐藏。此时重放 R1 的请求键只能得到历史回执。用新键引用 H1 返回 409，帖子仍隐藏。仅引用 H2 并通过授权检查后才能再次恢复。采纳和恢复的页面都应重查当前状态，不用历史回执覆盖后续决定。

### 状态码和错误对象

同步操作按契约返回 200 或 201，后台任务受理返回 202。204 表示成功且无响应体。错误对象必须包含 `code` 和 `message`，限流时附带 `retryAt`。下表汇总常见错误，各操作仅返回其契约列出的状态码。

| HTTP | 含义 | 调用方处理 |
| --- | --- | --- |
| 401 | 凭据错误或会话失效 | 提示重新认证 |
| 403 | 操作未获授权或来源、防伪校验失败 | 检查当前权限及防伪令牌 |
| 404 | 不存在或当前不可见 | 隐藏失效入口，避免泄露受限内容 |
| 409 | 登录名、状态或请求键冲突 | 核对原请求及当前状态 |
| 422 | 输入不符合约束 | 按字段说明修正参数 |
| 429 | 额度耗尽 | 等待 `retryAt` 指定的时间再重试 |

## 操作索引

以下路径省略统一前缀 `/api/v1`。点击操作名查看完整请求与响应。

<!-- operations -->

### 身份与个人空间

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`session`](reference/01-identity.md#op-session) | `GET /session` | 会话与防伪令牌 | UC-01、22 |
| [`login`](reference/01-identity.md#op-login) | `POST /session` | 登录 | UC-01 |
| [`logout`](reference/01-identity.md#op-logout) | `DELETE /session` | 退出 | UC-01 |
| [`register`](reference/01-identity.md#op-register) | `POST /members` | 注册 | UC-01 |
| [`profile`](reference/01-identity.md#op-profile) | `GET /members/{memberId}` | 公开个人主页 | UC-02 |
| [`editProfile`](reference/01-identity.md#op-editprofile) | `PUT /me/profile` | 修改本人资料 | UC-02 |
| [`bookmarks`](reference/01-identity.md#op-bookmarks) | `GET /me/bookmarks` | 本人收藏 | UC-03 |
| [`bookmark`](reference/01-identity.md#op-bookmark) | `PUT /me/bookmarks/{postId}` | 收藏 | UC-03、11 |
| [`unbookmark`](reference/01-identity.md#op-unbookmark) | `DELETE /me/bookmarks/{postId}` | 取消收藏 | UC-03 |
| [`follows`](reference/01-identity.md#op-follows) | `GET /me/follows` | 本人关注 | UC-03 |
| [`follow`](reference/01-identity.md#op-follow) | `PUT /me/follows/{kind}/{targetId}` | 关注目标 | UC-03 |
| [`unfollow`](reference/01-identity.md#op-unfollow) | `DELETE /me/follows/{kind}/{targetId}` | 取消关注 | UC-03 |
| [`history`](reference/01-identity.md#op-history) | `GET /me/history` | 最近阅读 | UC-03 |
| [`clearHistory`](reference/01-identity.md#op-clearhistory) | `DELETE /me/history` | 清空本人历史 | UC-03 |

### 内容与讨论

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`posts`](reference/02-community.md#op-posts) | `GET /posts` | 组合检索 | UC-07、15 |
| [`readPost`](reference/02-community.md#op-readpost) | `GET /posts/{postId}` | 查看原帖 | UC-07、15 |
| [`editPost`](reference/02-community.md#op-editpost) | `PUT /posts/{postId}` | 编辑已发布内容 | UC-04 |
| [`deletePost`](reference/02-community.md#op-deletepost) | `DELETE /posts/{postId}` | 删除本人帖子 | UC-04 |
| [`saveDraft`](reference/02-community.md#op-savedraft) | `POST /drafts` | 新建私有草稿 | UC-04 |
| [`drafts`](reference/02-community.md#op-drafts) | `GET /drafts` | 本人草稿 | UC-04 |
| [`publish`](reference/02-community.md#op-publish) | `POST /drafts/{draftId}/publication` | 发布站内稿件 | UC-04 |
| [`recommend`](reference/02-community.md#op-recommend) | `POST /recommendations` | 推荐外部资源 | UC-05 |
| [`adopt`](reference/02-community.md#op-adopt) | `PUT /questions/{questionId}/adoption` | 选择本题答案 | UC-06 |
| [`catalog`](reference/02-community.md#op-catalog) | `GET /catalog` | 板块、标签与公开来源 | UC-04、07、15 |
| [`draft`](reference/02-community.md#op-draft) | `GET /drafts/{draftId}` | 读取草稿 | UC-04、22 |
| [`replaceDraft`](reference/02-community.md#op-replacedraft) | `PUT /drafts/{draftId}` | 保存稿件 | UC-04 |
| [`removeDraft`](reference/02-community.md#op-removedraft) | `DELETE /drafts/{draftId}` | 删除草稿 | UC-04 |
| [`comments`](reference/02-community.md#op-comments) | `GET /posts/{postId}/comments` | 查看评论与回复 | UC-06 |
| [`addComment`](reference/02-community.md#op-addcomment) | `POST /posts/{postId}/comments` | 提交评论与回复 | UC-06、19、20 |
| [`answers`](reference/02-community.md#op-answers) | `GET /posts/{postId}/answers` | 查看问答答案 | UC-06 |
| [`addAnswer`](reference/02-community.md#op-addanswer) | `POST /posts/{postId}/answers` | 提交问答答案 | UC-06、19、20 |
| [`myReceipts`](reference/02-community.md#op-myreceipts) | `GET /receipts` | 查询本人的推荐回执 | UC-05 |
| [`receipt`](reference/02-community.md#op-receipt) | `GET /receipts/{receiptId}` | 查看推荐进度 | UC-05、10 |

### 采集与审核

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`decideIntake`](reference/03-intake.md#op-decideintake) | `POST /candidates/{candidateId}/decision` | 裁定待发布候选 | UC-10 |
| [`retryHarvest`](reference/03-intake.md#op-retryharvest) | `POST /harvest-runs/{runId}/retry` | 恢复原采集批次 | UC-09、23 |
| [`suggestSource`](reference/03-intake.md#op-suggestsource) | `POST /source-suggestions` | 建议内容源 | UC-08 |
| [`suggestions`](reference/03-intake.md#op-suggestions) | `GET /source-suggestions` | 查看来源建议 | UC-08 |
| [`sources`](reference/03-intake.md#op-sources) | `GET /sources` | 管理来源列表 | UC-08 |
| [`newSource`](reference/03-intake.md#op-newsource) | `POST /sources` | 添加订阅源 | UC-08 |
| [`updateSource`](reference/03-intake.md#op-updatesource) | `PUT /sources/{sourceId}` | 调整采集策略和启停 | UC-08 |
| [`harvest`](reference/03-intake.md#op-harvest) | `POST /sources/{sourceId}/runs` | 手动采集 | UC-09、23 |
| [`runs`](reference/03-intake.md#op-runs) | `GET /harvest-runs` | 逐源采集任务 | UC-09、21、23 |
| [`runItems`](reference/03-intake.md#op-runitems) | `GET /harvest-runs/{runId}/items` | 追查条目回执 | UC-09、21、23 |
| [`seeds`](reference/03-intake.md#op-seeds) | `POST /seed-imports` | 批量导入种子 | UC-10 |
| [`candidates`](reference/03-intake.md#op-candidates) | `GET /candidates` | 候选队列及匹配依据 | UC-10 |
| [`completeCandidate`](reference/03-intake.md#op-completecandidate) | `PUT /candidates/{candidateId}` | 补充候选元数据 | UC-10 |
| [`batchDecide`](reference/03-intake.md#op-batchdecide) | `POST /candidate-decisions` | 批量复核 | UC-10 |

### 评价与精选

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`vote`](reference/04-curation.md#op-vote) | `PUT /posts/{postId}/vote` | 评价、改向或撤回 | UC-11、19 |
| [`decideFeature`](reference/04-curation.md#op-decidefeature) | `POST /posts/{postId}/feature-decisions` | 精选与降权复核 | UC-12、13 |
| [`ignorePost`](reference/04-curation.md#op-ignorepost) | `PUT /me/filters/{postId}` | 不感兴趣 | UC-11 |
| [`unignorePost`](reference/04-curation.md#op-unignorepost) | `DELETE /me/filters/{postId}` | 恢复本人展示 | UC-11 |
| [`nominate`](reference/04-curation.md#op-nominate) | `POST /posts/{postId}/nominations` | 提名精选 | UC-12 |
| [`voteQueue`](reference/04-curation.md#op-votequeue) | `GET /vote-submissions` | 待复核评价 | UC-11、19 |
| [`featureQueue`](reference/04-curation.md#op-featurequeue) | `GET /feature-candidates` | 精选与降权复核队列 | UC-12、13 |

### 社区治理

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`reviewVote`](reference/05-governance.md#op-reviewvote) | `POST /vote-submissions/{submissionId}/review` | 复核具体票 | UC-19 |
| [`report`](reference/05-governance.md#op-report) | `POST /reports` | 举报帖子或回复 | UC-17 |
| [`reports`](reference/05-governance.md#op-reports) | `GET /reports` | 核实队列 | UC-17 |
| [`closeReport`](reference/05-governance.md#op-closereport) | `POST /reports/{reportId}/closure` | 处理举报 | UC-17 |
| [`restore`](reference/05-governance.md#op-restore) | `POST /moderation-decisions/{decisionId}/restoration` | 复核恢复 | UC-18 |
| [`reportStatus`](reference/05-governance.md#op-reportstatus) | `GET /reports/{reportId}` | 本人举报进度 | UC-17 |
| [`handle`](reference/05-governance.md#op-handle) | `PUT /reports/{reportId}/handling` | 开始核实、移交或接手 | UC-17 |
| [`direct`](reference/05-governance.md#op-direct) | `POST /moderation-decisions` | 直接版务 | UC-18 |
| [`restrict`](reference/05-governance.md#op-restrict) | `POST /members/{memberId}/restrictions` | 施加账号限制 | UC-18、19 |
| [`roles`](reference/05-governance.md#op-roles) | `PUT /members/{memberId}/roles` | 设置角色和版主管辖 | UC-18、22 |

### 通知与运营

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`inbox`](reference/06-notifications.md#op-inbox) | `GET /inbox` | 本人收件箱 | UC-20 |
| [`noticeAction`](reference/06-notifications.md#op-noticeaction) | `POST /inbox/actions` | 已读与归档 | UC-20 |
| [`announce`](reference/06-notifications.md#op-announce) | `POST /announcements` | 发系统公告 | UC-20 |
| [`audit`](reference/06-notifications.md#op-audit) | `GET /audit` | 检索审计记录 | UC-21 |
| [`stats`](reference/06-notifications.md#op-stats) | `GET /stats` | 查看运营统计 | UC-21 |

### 知识库

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`topics`](reference/07-library.md#op-topics) | `GET /topics` | 专题目录 | UC-14、15 |
| [`newTopic`](reference/07-library.md#op-newtopic) | `POST /topics` | 创建专题 | UC-14 |
| [`updateTopic`](reference/07-library.md#op-updatetopic) | `PUT /topics/{topicId}` | 编辑专题 | UC-14 |
| [`topicEntries`](reference/07-library.md#op-topicentries) | `GET /topics/{topicId}/entries` | 专题内文章 | UC-14、15 |
| [`collect`](reference/07-library.md#op-collect) | `PUT /topics/{topicId}/entries/{postId}` | 按原帖收录 | UC-14 |
| [`reorder`](reference/07-library.md#op-reorder) | `PUT /topics/{topicId}/order` | 调整目录顺序 | UC-14 |
| [`knowledge`](reference/07-library.md#op-knowledge) | `GET /knowledge/{postId}` | 知识详情 | UC-15 |
| [`correct`](reference/07-library.md#op-correct) | `POST /knowledge/{postId}/corrections` | 补充勘误并设置过时状态 | UC-15 |

<!-- /operations -->

## 内部模块接口

进程内调用复用同一份应用代码，模块内部函数不对浏览器开放。

| 调用 | 输入和输出 | 事务边界与失败策略 |
| --- | --- | --- |
| `identity.authorize` | 操作者、动作、对象 → 角色与管辖结果 | 任何写入前检查，案件裁定时复验。越权不落库 |
| `intake.accept_input` | 来源类别、输入键、元数据与策略 → 回执 | 规范化、关联或建候选、必要时发布和审计同事务。补齐缺链接后重新判断 |
| `community.publish` | 作者或任务、板块、稿件或原文版本 → 帖子号 | 校验类型、额度与唯一性。重复输入返回既有结果 |
| `curation.change_vote` | 帖子、动作人、方向、请求键 → 提交编号和状态 | 按帖锁内顺序更新窗口和资格。个人留存不计票，只有当前待复核票可确认 |
| `moderation.apply` | 案件或直接目标、操作者、动作与理由 → 决定号 | 同事务调用内容、审计和通知。并发结案读取首个决定 |
| `notifications.deliver` | 事件键、对象引用和接收者集合 → 现有或新收件记录 | 事件和接收者组合唯一，不重置已读、归档时间 |
| `reading.visible_posts` | 当前读者、入口、条件和游标 → 结果页 | 先过滤后去重，打开详情再次核权，知识条目带来源、过时和勘误 |
| 调度器 → Worker | 来源和批次 → 单源结果、任务号和计数 | 失败隔离，超时最多自动重试三次，失败后允许管理员手动重跑。已记录条目不重复写入 |

## 外部系统接口

采集进程仅访问获准的公开订阅源。周报、第三方内容 API 和 AI 建议属于可选扩展。

| 调用 | 输入和输出 | 事务边界与失败策略 |
| --- | --- | --- |
| Worker → 公开订阅源 | GET 获准的 HTTP(S) 地址 → RSS item 或 Atom entry | 请求前和重定向后核对公开地址，限制超时和响应大小。提取链接、标题、作者、摘要和时间。缺失的可选元数据留空，缺链接禁止发布 |
| 可选 AI 适配器 | 可公开的条目与领域 → 可编辑的建议及来源 | 超时回到规则或人工队列，禁止自动授予合规、发布、精选或收录资格 |

## 更新和验证

以 [OpenAPI 契约](openapi.yaml) 中的路径、模型、示例和错误响应为准。使用 Python 3.10 或更高版本，在仓库根目录执行以下命令。

```sh
python -m pip install openapi-spec-validator PyYAML "jsonschema[format]"
python api/generate_reference.py
python api/verify.py
```

修改契约后运行 [生成脚本](generate_reference.py)，将更新后的索引和分类手册一起提交。只检查时直接运行 [校验脚本](verify.py)。脚本检查契约结构、访问规则、示例与文档一致性。HTTP 服务行为仍需联调验证。
