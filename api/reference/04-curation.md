# 评价与精选 · 7 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`vote`](#op-vote) | `PUT /posts/{postId}/vote` | 评价、改向或撤回 | UC-11、19 |
| [`decideFeature`](#op-decidefeature) | `POST /posts/{postId}/feature-decisions` | 精选与降权复核 | UC-12、13 |
| [`ignorePost`](#op-ignorepost) | `PUT /me/filters/{postId}` | 不感兴趣 | UC-11 |
| [`unignorePost`](#op-unignorepost) | `DELETE /me/filters/{postId}` | 恢复本人展示 | UC-11 |
| [`nominate`](#op-nominate) | `POST /posts/{postId}/nominations` | 提名精选 | UC-12 |
| [`voteQueue`](#op-votequeue) | `GET /vote-submissions` | 待复核评价 | UC-11、19 |
| [`featureQueue`](#op-featurequeue) | `GET /feature-candidates` | 精选与降权复核队列 | UC-12、13 |

<a id="op-vote"></a>

## 评价、改向或撤回 · `vote`

`PUT /api/v1/posts/{postId}/vote`　·　需要登录

UC-11、19。作用于本人对该帖的选择，同向重试沿用首次时刻。无当前票时撤回返回 none。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Vote`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `direction` | string | 是 | 评价方向或撤回，可选值 `positive`、`negative`、`withdraw` |

### 请求示例

```http
PUT /api/v1/posts/51/vote HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "direction": "positive"
}
```

**另一种请求体**

```json
{
  "direction": "withdraw"
}
```

### 成功响应 · 200 · `VoteResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `direction` | string | 否 | 仅返回本人当前选择。个人票保留方向，未投或撤回时省略，withdraw 仅用于写请求，可选值 `positive`、`negative` |
| `submissionId` | string | 否 | 单次评价提交编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `personal`、`pending`、`effective`、`excluded`、`inactive`、`none` |
| `acceptedAt` | string (date-time) | 否 | 服务端受理时间 |

**有效正评**

```json
{
  "submissionId": "81",
  "status": "effective",
  "acceptedAt": "2026-12-17T10:00:00Z"
}
```

**无当前评价时撤回**

```json
{
  "status": "none"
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

<a id="op-decidefeature"></a>

## 精选与降权复核 · `decideFeature`

`POST /api/v1/posts/{postId}/feature-decisions`　·　需要登录

UC-12、13。限管理员，核对当前候选或原批准记录。只有公开且仍有资格时允许入选。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `FeatureDecision`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `action` | string | 是 | 执行的动作，可选值 `approve`、`return`、`restore_featured`、`restore_normal`、`maintain_downrank` |
| `reason` | string | 是 | approve 时仅填写公开入选理由，提交前须提示将公开。其他动作的理由仅供内部复核，最短长度 1 |

### 请求示例

```http
POST /api/v1/posts/51/feature-decisions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "approve",
  "reason": "步骤完整，已复核测试数据。"
}
```

### 成功响应 · 200 · `FeatureResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `featureState` | string | 是 | 裁定后的推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |

**响应示例**

```json
{
  "decisionId": "42",
  "featureState": "featured"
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

<a id="op-ignorepost"></a>

## 不感兴趣 · `ignorePost`

`PUT /api/v1/me/filters/{postId}`　·　需要登录

UC-11。仅过滤本人的推荐和关注展示。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
PUT /api/v1/me/filters/51 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
```

### 成功响应 · 200 · `Ack`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `accepted` | boolean | 是 | 请求是否被接受 |

**响应示例**

```json
{
  "accepted": true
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

<a id="op-unignorepost"></a>

## 恢复本人展示 · `unignorePost`

`DELETE /api/v1/me/filters/{postId}`　·　需要登录

UC-11。移除过滤偏好。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
DELETE /api/v1/me/filters/51 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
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

<a id="op-nominate"></a>

## 提名精选 · `nominate`

`POST /api/v1/posts/{postId}/nominations`　·　需要登录

UC-12。合资格成员、授权版主或管理员，复用未结束候选。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Restore`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/posts/51/nominations HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "reason": "复核原文后确认属于技术资料引用。"
}
```

### 成功响应 · 200 · `NominationResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `candidateId` | string | 是 | 候选编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "candidateId": "93"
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

<a id="op-votequeue"></a>

## 待复核评价 · `voteQueue`

`GET /api/v1/vote-submissions`　·　需要登录

UC-11、19。限管理员，按具体票受理次序展示。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/vote-submissions?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `VoteQueuePage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].postId` | string | 是 | 帖子编号，正整数的十进制字符串 |
| `items[].memberId` | string | 是 | 成员编号，正整数的十进制字符串 |
| `items[].submissionId` | string | 是 | 单次评价提交编号，正整数的十进制字符串 |
| `items[].acceptedAt` | string (date-time) | 是 | 服务端受理时间 |
| `items[].direction` | string | 是 | 评价方向或撤回，可选值 `positive`、`negative` |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "postId": "51",
      "memberId": "12",
      "submissionId": "81",
      "acceptedAt": "2026-12-17T10:00:00Z",
      "direction": "positive"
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

<a id="op-featurequeue"></a>

## 精选与降权复核队列 · `featureQueue`

`GET /api/v1/feature-candidates`　·　需要登录

UC-12、13。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `state` | 查询 | string | 否 | 当前状态，可选值 `candidate`、`downranked` |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/feature-candidates?state=candidate&limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `FeatureQueuePage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].post` | PostSummary | 是 | 原帖摘要 |
| `items[].post.id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `items[].post.title` | string | 是 | 标题，最短长度 1 |
| `items[].post.kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `items[].post.boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `items[].post.publishedAt` | string (date-time) | 是 | 发布时间 |
| `items[].post.tags` | string[] | 是 | 关联标签 |
| `items[].post.authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `items[].post.source` | string | 否 | 来源名称，最短长度 1 |
| `items[].post.outdated` | boolean | 否 | 是否已标记过时 |
| `items[].post.quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `items[].post.positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `items[].post.negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `items[].post.pinned` | boolean | 否 | 是否置顶 |
| `items[].post.locked` | boolean | 否 | 是否锁定 |
| `items[].post.updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `items[].post.excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `items[].post.externalUrl` | string (uri) | 否 | 外部原文链接 |
| `items[].post.highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `items[].post.authorName` | string | 否 | 作者显示名，最短长度 1 |
| `items[].post.recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `items[].post.externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `items[].post.myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `items[].post.featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `items[].basis` | string | 是 | 进入复核队列的依据，最短长度 1 |
| `items[].positiveVotes` | integer | 是 | 有效正评数，最小值 0 |
| `items[].negativeVotes` | integer | 是 | 有效低评数，最小值 0 |
| `items[].decisionHistory` | DecisionResult[] | 是 | 历次裁定 |
| `items[].decisionHistory[].decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `items[].decisionHistory[].action` | string | 是 | 执行的动作，最短长度 1 |
| `items[].decisionHistory[].decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `items[].decisionHistory[].reason` | string | 否 | 操作或处理原因，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "post": {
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
      "basis": "三次有效正评",
      "positiveVotes": 3,
      "negativeVotes": 0,
      "decisionHistory": []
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
