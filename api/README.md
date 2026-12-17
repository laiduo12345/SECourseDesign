# DevForum 接口设计

[OpenAPI 3.1 契约](openapi.yaml) · [SRS](../docs/srs.md) · [用例与模型](../docs/requirements-traceability-v1.md)

约定前缀 `/api/v1`，共 76 个操作。本文记录跨接口规则和进程内调用，参数、必填字段、返回模型与错误以 YAML 为准。I1 至 I3 使用同一份契约。周报、第三方内容 API 和可选 AI 属扩展，不影响 RSS、Atom、推荐、审核与阅读。

## 一次推荐的三种结果

已存在标题 ABCDE，两个条目均无摘要。成员用 `POST /api/v1/recommendations` 提交下列 JSON。授权会话、`X-CSRF-Token` 和 `Idempotency-Key` 放在请求头中。

```json
{"title":"ABCDEF","originalUrl":"https://example.org/article/7?utm_source=weekly","source":"工程周刊","boardId":"3","reason":"附有复现环境和测试数据。"}
```

1. 已登记同一规范地址或别名时，`outcome=linked`。读取者有权限时才返回 `postId`。
2. 地址不同但片段相似度为 4/5 时，`outcome=pending`。返回 `receiptId` 和 `candidateId`，公开列表无新增。管理员可核实为镜像后提交 `{"action":"link","resourceId":"67","reason":"核实为同篇镜像。"}`。回执沿用原 ID，结果更新为已关联。
3. 全新地址且无相似命中、字段和权限均满足时，`outcome=published`。直接进入常规流。`GET /receipts/{receiptId}` 可以重新查看处理进度。

## 协议和错误

- JSON 使用 camelCase，大整数 ID 用十进制字符串，题内答案序号为正整数。时间用带时区的 RFC 3339，列表按过滤条件和稳定排序返回不透明游标。改变筛选条件后从第一页开始。
- 先调用 `GET /session` 获得防伪令牌，登录时换发会话与新令牌。随机会话以安全 Cookie 传递，写请求同时检查同源与 `X-CSRF-Token`。退出立即撤销，服务端只存令牌摘要。认证、角色、对象归属、板块授权分步验证。
- 除注册、登录、退出外，写入以主体、operationId、目标和 `Idempotency-Key` 标识操作。绑定请求摘要与结果引用。重复同一请求返回原动作结果或相同回执引用，不重复执行。键相同而内容不同返回 409。重放仍需核权，不能恢复私有正文的访问权。`adopt` 还要检查题内键与答案的绑定。
- 401 会话失效，403 无权操作或防伪校验失败，404 不可见或不存在，409 状态或请求键冲突，422 输入无效，429 额度耗尽并附 `retryAt`。错误只返回可供界面解释的代码和原因。成功受理后台任务返回 202，删除成功 204 空响应。
- 只对本人公开草稿、关注、历史、收藏与通知。后台审核读取候选快照。版主仅能在管辖板块执行允许的动作，不能代替管理员裁定精选、下架或删除。批量审核逐项事务，一项拒绝不回滚其他项。恢复引用原决定，已删除对象不允许恢复。

## 内部调用与外部依赖

| 调用 | 输入和输出 | 事务边界与失败策略 |
| --- | --- | --- |
| `identity.authorize` | 操作者、动作、对象 → 角色与管辖结果 | 任何写入前检查，案件裁定时复验。越权不落库 |
| `intake.accept_input` | 来源类别、输入键、元数据与策略 → 回执 | 规范化、关联或建候选、必要时发布和审计同事务。补齐缺链接后重新判断 |
| `community.publish` | 作者或任务、板块、稿件或原文版本 → 帖子号 | 校验类型、额度与唯一性。重复输入返回既有结果 |
| `curation.change_vote` | 帖子、动作人、方向、请求键 → 提交编号和状态 | 按帖锁内顺序更新窗口和资格。个人留存不计票，只有当前待复核票可确认 |
| `moderation.apply` | 案件或直接目标、操作者、动作与理由 → 决定号 | 同事务调用内容、审计和通知。并发结案读取首个决定 |
| `notifications.deliver` | 事件键、对象引用和接收者集合 → 现有或新收件记录 | 事件和接收者组合唯一，不重置已读、归档时间 |
| `reading.visible_posts` | 当前读者、入口、条件和游标 → 结果页 | 先过滤后去重，打开详情再次核权，知识条目带来源、过时和勘误 |
| Worker → 公开订阅源 | GET 获准的 HTTP(S) 地址 → RSS item 或 Atom entry | 请求前和重定向后核对公开地址，限制超时和响应大小。提取链接、标题、作者、摘要和时间。缺失的可选元数据留空，缺链接禁止发布 |
| 调度器 → Worker | 来源和批次 → 单源结果、任务号和计数 | 失败隔离，超时最多自动重试三次，失败后允许管理员手动重跑。已记录条目不重复写入 |
| 可选 AI 适配器 | 可公开的条目与领域 → 可编辑的建议及来源 | 超时回到规则或人工队列，禁止自动授予合规、发布、精选或收录资格 |

## 契约复测

在临时 Python 环境安装 `openapi-spec-validator`、`PyYAML`、`jsonschema[format]`，从仓库根目录执行 `python api/verify.py`。结构、唯一操作名、写入头、安全声明与模型示例均应通过。契约校验不代表 HTTP 服务已实现。

## 操作索引

### 身份与个人空间

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `session` | `GET /session` | 会话与防伪令牌 | UC-01、22 |
| `login` | `POST /session` | 登录 | UC-01 |
| `logout` | `DELETE /session` | 退出 | UC-01 |
| `register` | `POST /members` | 注册 | UC-01 |
| `profile` | `GET /members/{memberId}` | 公开个人主页 | UC-02 |
| `editProfile` | `PUT /me/profile` | 修改本人资料 | UC-02 |
| `bookmarks` | `GET /me/bookmarks` | 本人收藏 | UC-03 |
| `bookmark` | `PUT /me/bookmarks/{postId}` | 收藏 | UC-03、11 |
| `unbookmark` | `DELETE /me/bookmarks/{postId}` | 取消收藏 | UC-03 |
| `follows` | `GET /me/follows` | 本人关注 | UC-03 |
| `follow` | `PUT /me/follows/{kind}/{targetId}` | 关注目标 | UC-03 |
| `unfollow` | `DELETE /me/follows/{kind}/{targetId}` | 取消关注 | UC-03 |
| `history` | `GET /me/history` | 最近阅读 | UC-03 |
| `clearHistory` | `DELETE /me/history` | 清空本人历史 | UC-03 |

### 内容与讨论

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `posts` | `GET /posts` | 组合检索 | UC-07、15 |
| `readPost` | `GET /posts/{postId}` | 查看原帖 | UC-07、15 |
| `editPost` | `PUT /posts/{postId}` | 编辑已发布内容 | UC-04 |
| `deletePost` | `DELETE /posts/{postId}` | 删除本人帖子 | UC-04 |
| `saveDraft` | `POST /drafts` | 新建私有草稿 | UC-04 |
| `drafts` | `GET /drafts` | 本人草稿 | UC-04 |
| `publish` | `POST /drafts/{draftId}/publication` | 发布站内稿件 | UC-04 |
| `recommend` | `POST /recommendations` | 推荐外部资源 | UC-05 |
| `adopt` | `PUT /questions/{questionId}/adoption` | 选择本题答案 | UC-06 |
| `catalog` | `GET /catalog` | 板块、标签与公开来源 | UC-04、07、15 |
| `draft` | `GET /drafts/{draftId}` | 读取草稿 | UC-04、22 |
| `replaceDraft` | `PUT /drafts/{draftId}` | 保存稿件 | UC-04 |
| `removeDraft` | `DELETE /drafts/{draftId}` | 删除草稿 | UC-04 |
| `comments` | `GET /posts/{postId}/comments` | 查看评论与回复 | UC-06 |
| `addComment` | `POST /posts/{postId}/comments` | 提交评论与回复 | UC-06、19、20 |
| `answers` | `GET /posts/{postId}/answers` | 查看问答答案 | UC-06 |
| `addAnswer` | `POST /posts/{postId}/answers` | 提交问答答案 | UC-06、19、20 |
| `receipt` | `GET /receipts/{receiptId}` | 查看推荐进度 | UC-05、10 |

### 采集与审核

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `decideIntake` | `POST /candidates/{candidateId}/decision` | 裁定待发布候选 | UC-10 |
| `retryHarvest` | `POST /harvest-runs/{runId}/retry` | 恢复原采集批次 | UC-09、23 |
| `suggestSource` | `POST /source-suggestions` | 建议内容源 | UC-08 |
| `suggestions` | `GET /source-suggestions` | 查看来源建议 | UC-08 |
| `sources` | `GET /sources` | 管理来源列表 | UC-08 |
| `newSource` | `POST /sources` | 添加订阅源 | UC-08 |
| `updateSource` | `PUT /sources/{sourceId}` | 调整采集策略和启停 | UC-08 |
| `harvest` | `POST /sources/{sourceId}/runs` | 手动采集 | UC-09、23 |
| `runs` | `GET /harvest-runs` | 逐源采集任务 | UC-09、21、23 |
| `runItems` | `GET /harvest-runs/{runId}/items` | 追查条目回执 | UC-09、21、23 |
| `seeds` | `POST /seed-imports` | 批量导入种子 | UC-10 |
| `candidates` | `GET /candidates` | 候选队列及匹配依据 | UC-10 |
| `completeCandidate` | `PUT /candidates/{candidateId}` | 补充候选元数据 | UC-10 |
| `batchDecide` | `POST /candidate-decisions` | 批量复核 | UC-10 |

### 评价与精选

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `vote` | `PUT /posts/{postId}/vote` | 评价、改向或撤回 | UC-11、19 |
| `decideFeature` | `POST /posts/{postId}/feature-decisions` | 精选与降权复核 | UC-12、13 |
| `ignorePost` | `PUT /me/filters/{postId}` | 不感兴趣 | UC-11 |
| `unignorePost` | `DELETE /me/filters/{postId}` | 恢复本人展示 | UC-11 |
| `nominate` | `POST /posts/{postId}/nominations` | 提名精选 | UC-12 |
| `voteQueue` | `GET /vote-submissions` | 待复核评价 | UC-11、19 |
| `featureQueue` | `GET /feature-candidates` | 精选与降权复核队列 | UC-12、13 |

### 社区治理

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `reviewVote` | `POST /vote-submissions/{submissionId}/review` | 复核具体票 | UC-19 |
| `report` | `POST /reports` | 举报帖子或回复 | UC-17 |
| `reports` | `GET /reports` | 核实队列 | UC-17 |
| `closeReport` | `POST /reports/{reportId}/closure` | 处理举报 | UC-17 |
| `restore` | `POST /moderation-decisions/{decisionId}/restoration` | 复核恢复 | UC-18 |
| `reportStatus` | `GET /reports/{reportId}` | 本人举报进度 | UC-17 |
| `handle` | `PUT /reports/{reportId}/handling` | 开始核实、移交或接手 | UC-17 |
| `direct` | `POST /moderation-decisions` | 直接版务 | UC-18 |
| `restrict` | `POST /members/{memberId}/restrictions` | 施加账号限制 | UC-18、19 |
| `roles` | `PUT /members/{memberId}/roles` | 设置角色和版主管辖 | UC-18、22 |

### 通知与运营

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `inbox` | `GET /inbox` | 本人收件箱 | UC-20 |
| `noticeAction` | `POST /inbox/actions` | 已读与归档 | UC-20 |
| `announce` | `POST /announcements` | 发系统公告 | UC-20 |
| `audit` | `GET /audit` | 检索审计记录 | UC-21 |
| `stats` | `GET /stats` | 查看运营统计 | UC-21 |

### 知识库

| 操作 | 路径 | 用处 | 用例 |
| --- | --- | --- | --- |
| `topics` | `GET /topics` | 专题目录 | UC-14、15 |
| `newTopic` | `POST /topics` | 创建专题 | UC-14 |
| `updateTopic` | `PUT /topics/{topicId}` | 编辑专题 | UC-14 |
| `topicEntries` | `GET /topics/{topicId}/entries` | 专题内文章 | UC-14、15 |
| `collect` | `PUT /topics/{topicId}/entries/{postId}` | 按原帖收录 | UC-14 |
| `reorder` | `PUT /topics/{topicId}/order` | 调整目录顺序 | UC-14 |
| `knowledge` | `GET /knowledge/{postId}` | 知识详情 | UC-15 |
| `correct` | `POST /knowledge/{postId}/corrections` | 补充勘误并设置过时状态 | UC-15 |
