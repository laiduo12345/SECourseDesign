# 内容与讨论 · 19 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`posts`](#op-posts) | `GET /posts` | 组合检索 | UC-07、15 |
| [`readPost`](#op-readpost) | `GET /posts/{postId}` | 查看原帖 | UC-07、15 |
| [`editPost`](#op-editpost) | `PUT /posts/{postId}` | 编辑已发布内容 | UC-04 |
| [`deletePost`](#op-deletepost) | `DELETE /posts/{postId}` | 删除本人帖子 | UC-04 |
| [`saveDraft`](#op-savedraft) | `POST /drafts` | 新建私有草稿 | UC-04 |
| [`drafts`](#op-drafts) | `GET /drafts` | 本人草稿 | UC-04 |
| [`publish`](#op-publish) | `POST /drafts/{draftId}/publication` | 发布站内稿件 | UC-04 |
| [`recommend`](#op-recommend) | `POST /recommendations` | 推荐外部资源 | UC-05 |
| [`adopt`](#op-adopt) | `PUT /questions/{questionId}/adoption` | 选择本题答案 | UC-06 |
| [`catalog`](#op-catalog) | `GET /catalog` | 板块、标签与公开来源 | UC-04、07、15 |
| [`draft`](#op-draft) | `GET /drafts/{draftId}` | 读取草稿 | UC-04、22 |
| [`replaceDraft`](#op-replacedraft) | `PUT /drafts/{draftId}` | 保存稿件 | UC-04 |
| [`removeDraft`](#op-removedraft) | `DELETE /drafts/{draftId}` | 删除草稿 | UC-04 |
| [`comments`](#op-comments) | `GET /posts/{postId}/comments` | 查看评论与回复 | UC-06 |
| [`addComment`](#op-addcomment) | `POST /posts/{postId}/comments` | 提交评论与回复 | UC-06、19、20 |
| [`answers`](#op-answers) | `GET /posts/{postId}/answers` | 查看问答答案 | UC-06 |
| [`addAnswer`](#op-addanswer) | `POST /posts/{postId}/answers` | 提交问答答案 | UC-06、19、20 |
| [`myReceipts`](#op-myreceipts) | `GET /receipts` | 查询本人的推荐回执 | UC-05 |
| [`receipt`](#op-receipt) | `GET /receipts/{receiptId}` | 查看推荐进度 | UC-05、10 |

<a id="op-posts"></a>

## 组合检索 · `posts`

`GET /api/v1/posts`　·　允许匿名访问，登录后按会话权限处理

UC-07、15。只返回可读内容，先筛选再排序分页。关注入口要求登录，多路命中只出现一次。常规入口默认按发布时间、帖子编号倒序。知识库额外返回过时标记和来源，latest 按收录时间，updated 按原帖更新时间，均以帖子编号倒序打破并列。精选首页使用已发布榜单顺序。切换条件后丢弃旧游标。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `entry` | 查询 | string | 否 | 阅读入口，可选值 `latest`、`board`、`questions`、`featured`、`following`、`library` |
| `q` | 查询 | string | 否 | 对可读原帖标题、正文或可展示摘要、标签名做字面子串匹配，通配符按普通字符处理，最短长度 1 |
| `boardId` | 查询 | string | 否 | 板块编号，正整数的十进制字符串 |
| `kind` | 查询 | string | 否 | 类型，可选值 `article`、`discussion`、`question`、`external` |
| `tag` | 查询 | string | 否 | 标签名称，最短长度 1 |
| `quality` | 查询 | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `source` | 查询 | string | 否 | 来源名称，最短长度 1 |
| `sort` | 查询 | string | 否 | 常规与知识库列表默认 latest，精选首页按榜单位置展示，可选值 `latest`、`updated`、`rank`，默认值 latest |
| `page` | 查询 | integer | 否 | 页码从 1 开始。不能与 cursor 同用，超出范围按最后一页返回。每次请求重新计算可见数据，最小值 1，最大值 2147483647 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |
| `authorId` | 查询 | string | 否 | 作者编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/posts?entry=latest&q=PostgreSQL&boardId=3&page=1&limit=20&authorId=12 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `PostPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `total` | integer | 否 | 指定 page 时返回当前筛选条件下可读的帖子总数，最小值 0 |
| `items` | PostSummary[] | 是 | 条目列表 |
| `items[].id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `items[].title` | string | 是 | 标题，最短长度 1 |
| `items[].kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `items[].boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `items[].publishedAt` | string (date-time) | 是 | 发布时间 |
| `items[].tags` | string[] | 是 | 关联标签 |
| `items[].authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `items[].source` | string | 否 | 来源名称，最短长度 1 |
| `items[].outdated` | boolean | 否 | 是否已标记过时 |
| `items[].quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `items[].positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `items[].negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `items[].pinned` | boolean | 否 | 是否置顶 |
| `items[].locked` | boolean | 否 | 是否锁定 |
| `items[].updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `items[].excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `items[].externalUrl` | string (uri) | 否 | 外部原文链接 |
| `items[].highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `items[].authorName` | string | 否 | 作者显示名，最短长度 1 |
| `items[].recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `items[].externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `items[].myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `items[].featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "id": "51",
      "boardId": "3",
      "title": "PostgreSQL 慢查询排查实践",
      "kind": "article",
      "publishedAt": "2026-12-17T09:15:00Z",
      "tags": [
        "PostgreSQL"
      ],
      "authorId": "12"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-readpost"></a>

## 查看原帖 · `readPost`

`GET /api/v1/posts/{postId}`　·　允许匿名访问，登录后按会话权限处理

UC-07、15。公开详情每次重查可见性，隐藏后返回 404。外部资源按授权返回摘要、原文入口和署名。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/posts/51 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `Post`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `version` | integer | 是 | 已发布帖子版本，供作者修订和删除时校验，最小值 1 |
| `summary` | PostSummary | 是 | 原帖的公开摘要与状态 |
| `summary.id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `summary.title` | string | 是 | 标题，最短长度 1 |
| `summary.kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `summary.boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `summary.publishedAt` | string (date-time) | 是 | 发布时间 |
| `summary.tags` | string[] | 是 | 关联标签 |
| `summary.authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `summary.source` | string | 否 | 来源名称，最短长度 1 |
| `summary.outdated` | boolean | 否 | 是否已标记过时 |
| `summary.quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `summary.positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `summary.negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `summary.pinned` | boolean | 否 | 是否置顶 |
| `summary.locked` | boolean | 否 | 是否锁定 |
| `summary.updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `summary.excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `summary.externalUrl` | string (uri) | 否 | 外部原文链接 |
| `summary.highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `summary.authorName` | string | 否 | 作者显示名，最短长度 1 |
| `summary.recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `summary.externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `summary.myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `summary.featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `bodyMarkdown` | string | 否 | Markdown 正文，最短长度 1 |
| `originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `attribution` | string | 否 | 署名或引用说明，最短长度 1 |
| `outdated` | boolean | 否 | 是否已标记过时 |
| `corrections` | object[] | 否 | 勘误记录 |
| `corrections[].appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `corrections[].note` | string | 是 | 勘误说明，最短长度 1 |
| `corrections[].recordedAt` | string (date-time) | 是 | 登记时间 |
| `myVote` | VoteResult | 否 | 本人对该帖的评价 |
| `myVote.direction` | string | 否 | 仅返回本人当前选择。个人票保留方向，未投或撤回时省略，withdraw 仅用于写请求，可选值 `positive`、`negative` |
| `myVote.submissionId` | string | 否 | 单次评价提交编号，正整数的十进制字符串 |
| `myVote.status` | string | 是 | 当前处理状态，可选值 `personal`、`pending`、`effective`、`excluded`、`inactive`、`none` |
| `myVote.acceptedAt` | string (date-time) | 否 | 服务端受理时间 |
| `bookmarked` | boolean | 否 | 本人是否已收藏 |
| `reason` | string | 否 | 外链投稿的推荐理由，与公开入选理由分开，最短长度 1 |

**响应示例**

```json
{
  "summary": {
    "id": "51",
    "boardId": "3",
    "title": "PostgreSQL 慢查询排查实践",
    "kind": "article",
    "publishedAt": "2026-12-17T09:15:00Z",
    "tags": [
      "PostgreSQL"
    ],
    "authorId": "12"
  },
  "version": 1,
  "bodyMarkdown": "先对照执行计划，再检查索引选择。",
  "bookmarked": false,
  "myVote": {
    "status": "personal",
    "direction": "negative"
  }
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-editpost"></a>

## 编辑已发布内容 · `editPost`

`PUT /api/v1/posts/{postId}`　·　需要登录

UC-04。仅作者可修订公开帖子，外链不得替换原文身份。省略板块时保留原板块。转移要求作者为管理员或同时管辖两个板块的版主。版本过期返回 409 POST_VERSION_CONFLICT。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Post-Version` | 请求头 | integer | 是 | 详情中的 version 或上次修订成功返回的版本。重试沿用原请求版本，最小值 1 |

**JSON 请求体 · `EditPost`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | string | 是 | 标题，最短长度 1 |
| `bodyMarkdown` | string | 否 | 站内文章、讨论和问答必填。外链帖可省略或传空字符串，保留原正文。若提供新正文，须包含非空白字符 |
| `tags` | string[] | 是 | 关联标签 |
| `boardId` | string | 否 | 板块编号，正整数的十进制字符串 |

### 请求示例

```http
PUT /api/v1/posts/51 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
X-Post-Version: 1
Content-Type: application/json

{
  "title": "PostgreSQL 慢查询排查实践",
  "bodyMarkdown": "先对照执行计划，再检查索引选择。",
  "tags": [
    "PostgreSQL"
  ]
}
```

**另一种请求体**

```json
{
  "title": "外链推荐标题修订",
  "tags": [
    "PostgreSQL"
  ]
}
```

### 成功响应 · 200 · `PublishResult`

响应头 `X-Post-Version: 2`。本次修订产生的新版本。同键重试返回原回执中的版本。

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `postId` | string | 是 | 帖子编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "postId": "51"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-deletepost"></a>

## 删除本人帖子 · `deletePost`

`DELETE /api/v1/posts/{postId}`　·　需要登录

UC-04。仅作者可删除自己的公开帖子。版本过期返回 409 POST_VERSION_CONFLICT。删除后撤下全部公开入口并保留审计依据，原请求重放仍返回 204。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Post-Version` | 请求头 | integer | 是 | 详情中的 version 或上次修订成功返回的版本。重试沿用原请求版本，最小值 1 |

无请求体。

### 请求示例

```http
DELETE /api/v1/posts/51 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
X-Post-Version: 1
```

### 成功响应 · 204

请求成功。无响应体。

```http
HTTP/1.1 204 No Content
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-savedraft"></a>

## 新建私有草稿 · `saveDraft`

`POST /api/v1/drafts`　·　需要登录

UC-04。仅本人可以读写。允许暂缺发布必填项。标签按集合保存，外链补充字段仅适用于 external 类型。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Draft`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `kind` | string | 是 | 稿件类型，可选值 `article`、`discussion`、`question`、`external` |
| `title` | string | 否 | 标题，最短长度 1 |
| `boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `bodyMarkdown` | string | 否 | Markdown 正文，最短长度 1 |
| `tags` | string[] | 否 | 关联标签 |
| `originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `source` | string | 否 | 来源名称，最短长度 1 |
| `reason` | string | 否 | 推荐外部原文的理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/drafts HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "kind": "article",
  "boardId": "3",
  "title": "PostgreSQL 慢查询排查实践",
  "bodyMarkdown": "先对照执行计划，再检查索引选择。",
  "tags": [
    "PostgreSQL"
  ]
}
```

### 成功响应 · 201 · `DraftResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `draftId` | string | 是 | 草稿编号，正整数的十进制字符串 |
| `version` | integer | 是 | 草稿版本，创建时为 1，最小值 1 |
| `updatedAt` | string (date-time) | 是 | 最后修改时间 |

**响应示例**

```json
{
  "draftId": "11",
  "version": 1,
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-drafts"></a>

## 本人草稿 · `drafts`

`GET /api/v1/drafts`　·　需要登录

UC-04。含已送审的本人草稿，按更新时间、稿号降序排列。续页时原样传回 nextCursor。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/drafts?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `DraftsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | DraftView[] | 是 | 条目列表 |
| `items[].draftId` | string | 是 | 草稿编号，正整数的十进制字符串 |
| `items[].version` | integer | 是 | 本次读取的草稿版本，最小值 1 |
| `items[].state` | string | 是 | 当前状态，可选值 `draft`、`pending` |
| `items[].content` | Draft | 是 | 稿件内容 |
| `items[].content.kind` | string | 是 | 稿件类型，可选值 `article`、`discussion`、`question`、`external` |
| `items[].content.title` | string | 否 | 标题，最短长度 1 |
| `items[].content.boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `items[].content.bodyMarkdown` | string | 否 | Markdown 正文，最短长度 1 |
| `items[].content.tags` | string[] | 否 | 关联标签 |
| `items[].content.originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `items[].content.source` | string | 否 | 来源名称，最短长度 1 |
| `items[].content.reason` | string | 否 | 推荐外部原文的理由，最短长度 1 |
| `items[].updatedAt` | string (date-time) | 是 | 最后修改时间 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "draftId": "11",
      "version": 1,
      "state": "draft",
      "content": {
        "kind": "article",
        "boardId": "3",
        "title": "PostgreSQL 慢查询排查实践",
        "bodyMarkdown": "先对照执行计划，再检查索引选择。",
        "tags": [
          "PostgreSQL"
        ]
      },
      "updatedAt": "2026-12-17T10:00:00Z"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-publish"></a>

## 发布站内稿件 · `publish`

`POST /api/v1/drafts/{draftId}/publication`　·　需要登录

UC-04。仅作者可发布。按确认的草稿版本发布，版本过期返回 409 DRAFT_VERSION_CONFLICT。同键重试沿用原版本。外链稿走推荐接口。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `draftId` | 路径 | string | 是 | 草稿编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Draft-Version` | 请求头 | integer | 是 | 上次读取或保存得到的草稿版本，最小值 1 |

无请求体。

### 请求示例

```http
POST /api/v1/drafts/11/publication HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
X-Draft-Version: 1
```

### 成功响应 · 200 · `PublishResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `postId` | string | 是 | 帖子编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "postId": "51"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |

<a id="op-recommend"></a>

## 推荐外部资源 · `recommend`

`POST /api/v1/recommendations`　·　需要登录

UC-05。检查外链资格和草稿归属。规范地址或已确认别名命中时关联原文（linked）。不同地址的相似度达到 0.80 时转人工审核（pending），管理员可通过候选裁定将回执从待审更新为已关联。全新且合规的内容直接发布（published）。三种结果都返回 200，可按回执编号查询进度。使用草稿时先保存并传回版本，五个必填字段必须与草稿一致。版本或内容不一致返回 409。原键重试返回同一回执的最新进度。查重不可用时新推荐返回 503，不发布或写入回执。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Draft-Version` | 请求头 | integer | 否 | 携带 draftId 时必填，使用最近保存的草稿版本。直接填表时省略，最小值 1 |

**JSON 请求体 · `Recommendation`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | string | 是 | 标题，最短长度 1 |
| `originalUrl` | string (uri) | 是 | 绝对 HTTP(S) 原文地址，去掉锚点和 utm_* 参数后最多 2600 个 UTF-8 字节，格式错误或超长返回 422，仅 HTTP(S) |
| `source` | string | 是 | 来源名称，最短长度 1 |
| `boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |
| `summary` | string | 否 | 摘要，最短长度 1 |
| `draftId` | string | 否 | 草稿编号，正整数的十进制字符串 |

### 请求示例

```http
POST /api/v1/recommendations HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "title": "PostgreSQL 慢查询排查实践",
  "originalUrl": "https://example.org/article/7?utm_source=weekly",
  "source": "工程周刊",
  "boardId": "3",
  "reason": "包含执行计划与索引调整前后的对比。"
}
```

### 成功响应 · 200 · `Receipt`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| `outcome` | string | 是 | 本次处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| `postId` | string | 否 | 原帖当前可读时才返回，正整数的十进制字符串 |
| `candidateId` | string | 否 | 候选编号，正整数的十进制字符串 |
| `reason` | string | 否 | 退回或失败时说明原因，最短长度 1 |
| `mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |

**新原文直接发布**

```json
{
  "receiptId": "302",
  "outcome": "published",
  "postId": "68"
}
```

**同一原文已存在且原帖可读**

```json
{
  "receiptId": "301",
  "outcome": "linked",
  "postId": "67"
}
```

**疑似重复，等待人工审核**

```json
{
  "receiptId": "301",
  "outcome": "pending",
  "candidateId": "91"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |
| 503 | 查重服务或数据库暂不可用 | `{"code": "DEDUP_UNAVAILABLE", "message": "外链查重暂不可用，请稍后重试。"}` |

<a id="op-adopt"></a>

## 选择本题答案 · `adopt`

`PUT /api/v1/questions/{questionId}/adoption`　·　需要登录

UC-06。仅提问者。重放返回首次回执，已是当前答案则不再触发通知。先采纳 A 再改选 B，重放 A 的请求仍返回 A 的首次回执。客户端重查 answers，以最新 adopted 标记显示 B。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `questionId` | 路径 | string | 是 | 问题帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Adopt`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `answerNo` | integer | 是 | 题内答案序号，最小值 1 |

### 请求示例

```http
PUT /api/v1/questions/52/adoption HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "answerNo": 2
}
```

### 成功响应 · 200 · `AdoptionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `adoptionId` | string | 是 | 采纳记录编号，正整数的十进制字符串 |
| `answerNo` | integer | 是 | 题内答案序号，最小值 1 |
| `changed` | boolean | 是 | 本次是否改变采纳结果 |

**响应示例**

```json
{
  "adoptionId": "24",
  "answerNo": 2,
  "changed": true
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-catalog"></a>

## 板块、标签与公开来源 · `catalog`

`GET /api/v1/catalog`　·　允许匿名访问，登录后按会话权限处理

UC-04、07、15。提供筛选和投稿选项，不公开内部订阅配置。

### 请求参数

无必填请求参数。

无请求体。

### 请求示例

```http
GET /api/v1/catalog HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `Catalog`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `boards` | object[] | 是 | 可见板块 |
| `boards[].id` | string | 是 | 记录编号，正整数的十进制字符串 |
| `boards[].name` | string | 是 | 显示名称，最短长度 1 |
| `tags` | object[] | 是 | 关联标签 |
| `tags[].id` | string | 是 | 记录编号，正整数的十进制字符串 |
| `tags[].name` | string | 是 | 显示名称，最短长度 1 |
| `sources` | object[] | 是 | 公开内容源 |
| `sources[].id` | string | 是 | 记录编号，正整数的十进制字符串 |
| `sources[].name` | string | 是 | 显示名称，最短长度 1 |

**响应示例**

```json
{
  "boards": [
    {
      "id": "3",
      "name": "数据库"
    }
  ],
  "tags": [
    {
      "id": "7",
      "name": "PostgreSQL"
    }
  ],
  "sources": [
    {
      "id": "8",
      "name": "工程周刊"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-draft"></a>

## 读取草稿 · `draft`

`GET /api/v1/drafts/{draftId}`　·　需要登录

UC-04、22。仅作者。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `draftId` | 路径 | string | 是 | 草稿编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/drafts/11 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `DraftView`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `draftId` | string | 是 | 草稿编号，正整数的十进制字符串 |
| `version` | integer | 是 | 本次读取的草稿版本，最小值 1 |
| `state` | string | 是 | 当前状态，可选值 `draft`、`pending` |
| `content` | Draft | 是 | 稿件内容 |
| `content.kind` | string | 是 | 稿件类型，可选值 `article`、`discussion`、`question`、`external` |
| `content.title` | string | 否 | 标题，最短长度 1 |
| `content.boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `content.bodyMarkdown` | string | 否 | Markdown 正文，最短长度 1 |
| `content.tags` | string[] | 否 | 关联标签 |
| `content.originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `content.source` | string | 否 | 来源名称，最短长度 1 |
| `content.reason` | string | 否 | 推荐外部原文的理由，最短长度 1 |
| `updatedAt` | string (date-time) | 是 | 最后修改时间 |

**响应示例**

```json
{
  "draftId": "11",
  "version": 1,
  "state": "draft",
  "content": {
    "kind": "article",
    "boardId": "3",
    "title": "PostgreSQL 慢查询排查实践",
    "bodyMarkdown": "先对照执行计划，再检查索引选择。",
    "tags": [
      "PostgreSQL"
    ]
  },
  "updatedAt": "2026-12-17T10:00:00Z"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-replacedraft"></a>

## 保存稿件 · `replaceDraft`

`PUT /api/v1/drafts/{draftId}`　·　需要登录

UC-04。仅作者可整稿替换未送审草稿。传入当前版本，保存成功后版本加一。超时重试沿用原版本、原内容和原请求键。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `draftId` | 路径 | string | 是 | 草稿编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Draft-Version` | 请求头 | integer | 是 | 上次读取或保存得到的草稿版本，最小值 1 |

**JSON 请求体 · `Draft`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `kind` | string | 是 | 稿件类型，可选值 `article`、`discussion`、`question`、`external` |
| `title` | string | 否 | 标题，最短长度 1 |
| `boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `bodyMarkdown` | string | 否 | Markdown 正文，最短长度 1 |
| `tags` | string[] | 否 | 关联标签 |
| `originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `source` | string | 否 | 来源名称，最短长度 1 |
| `reason` | string | 否 | 推荐外部原文的理由，最短长度 1 |

### 请求示例

```http
PUT /api/v1/drafts/11 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
X-Draft-Version: 1
Content-Type: application/json

{
  "kind": "article",
  "boardId": "3",
  "title": "PostgreSQL 慢查询排查实践",
  "bodyMarkdown": "先对照执行计划，再检查索引选择。",
  "tags": [
    "PostgreSQL"
  ]
}
```

### 成功响应 · 200 · `DraftResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `draftId` | string | 是 | 草稿编号，正整数的十进制字符串 |
| `version` | integer | 是 | 草稿版本，创建时为 1，最小值 1 |
| `updatedAt` | string (date-time) | 是 | 最后修改时间 |

**响应示例**

```json
{
  "draftId": "11",
  "version": 2,
  "updatedAt": "2026-12-17T10:05:00Z"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 版本过期（DRAFT_VERSION_CONFLICT）、状态不可写（DRAFT_STATE_CONFLICT）或请求键冲突（IDEMPOTENCY_CONFLICT） | `{"code": "DRAFT_VERSION_CONFLICT", "message": "草稿已更新，请重新读取。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-removedraft"></a>

## 删除草稿 · `removeDraft`

`DELETE /api/v1/drafts/{draftId}`　·　需要登录

UC-04。仅作者可删除当前版本的未送审草稿。重试原请求仍返回 204。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `draftId` | 路径 | string | 是 | 草稿编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |
| `X-Draft-Version` | 请求头 | integer | 是 | 上次读取或保存得到的草稿版本，最小值 1 |

无请求体。

### 请求示例

```http
DELETE /api/v1/drafts/11 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
X-Draft-Version: 1
```

### 成功响应 · 204

请求成功。无响应体。

```http
HTTP/1.1 204 No Content
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 版本过期（DRAFT_VERSION_CONFLICT）、状态不可写（DRAFT_STATE_CONFLICT）或请求键冲突（IDEMPOTENCY_CONFLICT） | `{"code": "DRAFT_VERSION_CONFLICT", "message": "草稿已更新，请重新读取。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-comments"></a>

## 查看评论与回复 · `comments`

`GET /api/v1/posts/{postId}/comments`　·　允许匿名访问，登录后按会话权限处理

UC-06。未指定 page 时按编号平铺。页码模式按可见主评论分页，每组附前两条可见回复。父评论隐藏时可见子评论独立成组。指定 threadId 时返回主评论和当前页的楼内回复，保留直接父编号。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `page` | 查询 | integer | 否 | 页码从 1 开始。不能与 cursor 同用，超出范围按最后一页返回。每次请求重新计算可见数据，最小值 1，最大值 2147483647 |
| `threadId` | 查询 | string | 否 | 当前帖的主评论编号，需与 page 同用，正整数的十进制字符串 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/posts/51/comments?page=1&threadId=101&limit=20 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `CommentsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `total` | integer | 否 | 页码模式下主评论总数，指定 threadId 时是该楼回复总数，最小值 0 |
| `items` | Comment[] | 是 | 条目列表 |
| `items[].authorName` | string | 否 | 作者的公开昵称，缺失时使用成员编号，最短长度 1 |
| `items[].parentName` | string | 否 | 可见父评论的作者显示名，隐藏或不存在时省略，最短长度 1 |
| `items[].replyCount` | integer | 否 | 页码模式下主评论的可见楼内回复数，含多级回复，最小值 0 |
| `items[].commentId` | string | 是 | 评论或回复编号，正整数的十进制字符串 |
| `items[].authorId` | string | 是 | 作者编号，正整数的十进制字符串 |
| `items[].body` | string | 是 | 正文，最短长度 1 |
| `items[].parentId` | string | 否 | 被回复的评论编号，正整数的十进制字符串 |
| `items[].createdAt` | string (date-time) | 是 | 创建时间 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "commentId": "101",
      "authorId": "25",
      "createdAt": "2026-12-17T10:00:00Z",
      "body": "能否补充调整前的扫描行数？"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-addcomment"></a>

## 提交评论与回复 · `addComment`

`POST /api/v1/posts/{postId}/comments`　·　需要登录

UC-06、19、20。核对类型、配额、重复文本和锁定状态，提及和回复生成通知。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `CommentInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `body` | string | 是 | 正文，最短长度 1 |
| `parentId` | string | 否 | 被回复的评论编号，正整数的十进制字符串 |
| `mentionIds` | string[] | 否 | 提及的成员编号 |

### 请求示例

```http
POST /api/v1/posts/51/comments HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "body": "能否补充调整前的扫描行数？"
}
```

### 成功响应 · 201 · `Comment`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `authorName` | string | 否 | 作者的公开昵称，缺失时使用成员编号，最短长度 1 |
| `parentName` | string | 否 | 可见父评论的作者显示名，隐藏或不存在时省略，最短长度 1 |
| `replyCount` | integer | 否 | 页码模式下主评论的可见楼内回复数，含多级回复，最小值 0 |
| `commentId` | string | 是 | 评论或回复编号，正整数的十进制字符串 |
| `authorId` | string | 是 | 作者编号，正整数的十进制字符串 |
| `body` | string | 是 | 正文，最短长度 1 |
| `parentId` | string | 否 | 被回复的评论编号，正整数的十进制字符串 |
| `createdAt` | string (date-time) | 是 | 创建时间 |

**响应示例**

```json
{
  "commentId": "101",
  "authorId": "25",
  "createdAt": "2026-12-17T10:00:00Z",
  "body": "能否补充调整前的扫描行数？"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |

<a id="op-answers"></a>

## 查看问答答案 · `answers`

`GET /api/v1/posts/{postId}/answers`　·　允许匿名访问，登录后按会话权限处理

UC-06。按答案编号排序。页码模式返回当前已采纳答案所在页，游标模式保留采纳变更校验。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `page` | 查询 | integer | 否 | 页码从 1 开始。不能与 cursor 同用，超出范围按最后一页返回。每次请求重新计算可见数据，最小值 1，最大值 2147483647 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/posts/52/answers?page=1&limit=20 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `AnswersPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `total` | integer | 否 | 页码模式下的答案总数，最小值 0 |
| `adoptedPage` | integer | 否 | 页码模式下已采纳答案所在页，无采纳时省略，最小值 1 |
| `items` | Answer[] | 是 | 条目列表 |
| `items[].authorName` | string | 否 | 作者的公开昵称，缺失时使用成员编号，最短长度 1 |
| `items[].answerNo` | integer | 是 | 题内答案序号，最小值 1 |
| `items[].authorId` | string | 是 | 作者编号，正整数的十进制字符串 |
| `items[].body` | string | 是 | 正文，最短长度 1 |
| `items[].adopted` | boolean | 是 | 是否为当前采纳的答案 |
| `items[].createdAt` | string (date-time) | 是 | 创建时间 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "answerNo": 2,
      "authorId": "25",
      "createdAt": "2026-12-17T10:00:00Z",
      "adopted": false,
      "body": "建议先查看执行计划中的实际行数和估计行数。"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-addanswer"></a>

## 提交问答答案 · `addAnswer`

`POST /api/v1/posts/{postId}/answers`　·　需要登录

UC-06、19、20。核对类型、配额、重复文本和锁定状态，提及和回复生成通知。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `AnswerInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `body` | string | 是 | 正文，最短长度 1 |

### 请求示例

```http
POST /api/v1/posts/52/answers HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "body": "建议先查看执行计划中的实际行数和估计行数。"
}
```

### 成功响应 · 201 · `Answer`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `authorName` | string | 否 | 作者的公开昵称，缺失时使用成员编号，最短长度 1 |
| `answerNo` | integer | 是 | 题内答案序号，最小值 1 |
| `authorId` | string | 是 | 作者编号，正整数的十进制字符串 |
| `body` | string | 是 | 正文，最短长度 1 |
| `adopted` | boolean | 是 | 是否为当前采纳的答案 |
| `createdAt` | string (date-time) | 是 | 创建时间 |

**响应示例**

```json
{
  "answerNo": 2,
  "authorId": "25",
  "createdAt": "2026-12-17T10:00:00Z",
  "adopted": false,
  "body": "建议先查看执行计划中的实际行数和估计行数。"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |

<a id="op-myreceipts"></a>

## 查询本人的推荐回执 · `myReceipts`

`GET /api/v1/receipts`　·　需要登录

UC-05。按回执编号倒序列出本人的推荐，可按稿号筛选。管理员也只列出本人的输入。查询详情时重新判定原帖可见性。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `draftId` | 查询 | string | 否 | 提交推荐时使用的草稿编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页的末项回执编号，正整数的十进制字符串 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/receipts?draftId=11&cursor=310&limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `ReceiptsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | ReceiptEntry[] | 是 | 本人的推荐回执 |
| `items[].receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| `items[].title` | string | 是 | 本人推荐时填写的标题，最短长度 1 |
| `items[].outcome` | string | 是 | 当前处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| `items[].draftId` | string | 否 | 提交时使用的草稿编号，正整数的十进制字符串 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，正整数的十进制字符串 |

**响应示例**

```json
{
  "items": [
    {
      "receiptId": "301",
      "title": "PostgreSQL 慢查询排查实践",
      "outcome": "pending",
      "draftId": "11"
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-receipt"></a>

## 查看推荐进度 · `receipt`

`GET /api/v1/receipts/{receiptId}`　·　需要登录

UC-05、10。限提交者与管理员。隐藏后省略原帖入口。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `receiptId` | 路径 | string | 是 | 输入回执编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/receipts/301 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `Receipt`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| `outcome` | string | 是 | 本次处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| `postId` | string | 否 | 原帖当前可读时才返回，正整数的十进制字符串 |
| `candidateId` | string | 否 | 候选编号，正整数的十进制字符串 |
| `reason` | string | 否 | 退回或失败时说明原因，最短长度 1 |
| `mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "receiptId": "301",
  "outcome": "linked",
  "postId": "67"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
