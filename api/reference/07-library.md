# 知识库 · 8 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`topics`](#op-topics) | `GET /topics` | 专题目录 | UC-14、15 |
| [`newTopic`](#op-newtopic) | `POST /topics` | 创建专题 | UC-14 |
| [`updateTopic`](#op-updatetopic) | `PUT /topics/{topicId}` | 编辑专题 | UC-14 |
| [`topicEntries`](#op-topicentries) | `GET /topics/{topicId}/entries` | 专题内文章 | UC-14、15 |
| [`collect`](#op-collect) | `PUT /topics/{topicId}/entries/{postId}` | 按原帖收录 | UC-14 |
| [`reorder`](#op-reorder) | `PUT /topics/{topicId}/order` | 调整目录顺序 | UC-14 |
| [`knowledge`](#op-knowledge) | `GET /knowledge/{postId}` | 知识详情 | UC-15 |
| [`correct`](#op-correct) | `POST /knowledge/{postId}/corrections` | 补充勘误并设置过时状态 | UC-15 |

<a id="op-topics"></a>

## 专题目录 · `topics`

`GET /api/v1/topics`　·　允许匿名访问，登录后按会话权限处理

UC-14、15。只返回公开目录。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/topics?limit=20 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `TopicsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | Topic[] | 是 | 条目列表 |
| `items[].topicId` | string | 是 | 专题编号，正整数的十进制字符串 |
| `items[].details` | TopicInput | 是 | 专题信息 |
| `items[].details.title` | string | 是 | 标题，最短长度 1 |
| `items[].details.coverUrl` | string | 否 | 专题封面链接 |
| `items[].details.intro` | string | 否 | 专题简介 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "topicId": "9",
      "details": {
        "title": "数据库故障排查",
        "intro": "整理可复现的排障步骤。"
      }
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-newtopic"></a>

## 创建专题 · `newTopic`

`POST /api/v1/topics`　·　需要登录

UC-14。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `TopicInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | string | 是 | 标题，最短长度 1 |
| `coverUrl` | string | 否 | 专题封面链接 |
| `intro` | string | 否 | 专题简介 |

### 请求示例

```http
POST /api/v1/topics HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "title": "数据库故障排查",
  "intro": "整理可复现的排障步骤。"
}
```

### 成功响应 · 201 · `Topic`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `topicId` | string | 是 | 专题编号，正整数的十进制字符串 |
| `details` | TopicInput | 是 | 专题信息 |
| `details.title` | string | 是 | 标题，最短长度 1 |
| `details.coverUrl` | string | 否 | 专题封面链接 |
| `details.intro` | string | 否 | 专题简介 |

**响应示例**

```json
{
  "topicId": "9",
  "details": {
    "title": "数据库故障排查",
    "intro": "整理可复现的排障步骤。"
  }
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

<a id="op-updatetopic"></a>

## 编辑专题 · `updateTopic`

`PUT /api/v1/topics/{topicId}`　·　需要登录

UC-14。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `topicId` | 路径 | string | 是 | 专题编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `TopicInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | string | 是 | 标题，最短长度 1 |
| `coverUrl` | string | 否 | 专题封面链接 |
| `intro` | string | 否 | 专题简介 |

### 请求示例

```http
PUT /api/v1/topics/9 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "title": "数据库故障排查",
  "intro": "整理可复现的排障步骤。"
}
```

### 成功响应 · 200 · `Topic`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `topicId` | string | 是 | 专题编号，正整数的十进制字符串 |
| `details` | TopicInput | 是 | 专题信息 |
| `details.title` | string | 是 | 标题，最短长度 1 |
| `details.coverUrl` | string | 否 | 专题封面链接 |
| `details.intro` | string | 否 | 专题简介 |

**响应示例**

```json
{
  "topicId": "9",
  "details": {
    "title": "数据库故障排查",
    "intro": "整理可复现的排障步骤。"
  }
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

<a id="op-topicentries"></a>

## 专题内文章 · `topicEntries`

`GET /api/v1/topics/{topicId}/entries`　·　允许匿名访问，登录后按会话权限处理

UC-14、15。按专题位置，重新过滤不可读条目。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `topicId` | 路径 | string | 是 | 专题编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/topics/9/entries?limit=20 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `TopicEntriesPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | KnowledgeItem[] | 是 | 条目列表 |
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
| `items[].source` | string | 是 | 来源名称，最短长度 1 |
| `items[].outdated` | boolean | 是 | 是否已标记过时 |
| `items[].corrections` | object[] | 是 | 勘误记录 |
| `items[].corrections[].appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `items[].corrections[].note` | string | 是 | 勘误说明，最短长度 1 |
| `items[].corrections[].recordedAt` | string (date-time) | 是 | 登记时间 |
| `items[].originalPath` | string | 是 | 站内原讨论的相对路径，打开时再次核验可见性，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "post": {
        "id": "1",
        "title": "升级案例",
        "kind": "article",
        "boardId": "3",
        "publishedAt": "2026-12-17T00:00:00Z",
        "tags": [
          "数据库"
        ]
      },
      "source": "站内",
      "outdated": true,
      "corrections": [
        {
          "appliesTo": "v2",
          "note": "该选项已变更",
          "recordedAt": "2026-12-17T10:00:00Z"
        }
      ],
      "originalPath": "/posts/1"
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

<a id="op-collect"></a>

## 按原帖收录 · `collect`

`PUT /api/v1/topics/{topicId}/entries/{postId}`　·　需要登录

UC-14。管理员复用已有知识条目，首次收录触发通知。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `topicId` | 路径 | string | 是 | 专题编号，正整数的十进制字符串 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
PUT /api/v1/topics/9/entries/1 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
```

### 成功响应 · 200 · `KnowledgeItem`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `post` | PostSummary | 是 | 原帖摘要 |
| `post.id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `post.title` | string | 是 | 标题，最短长度 1 |
| `post.kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `post.boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `post.publishedAt` | string (date-time) | 是 | 发布时间 |
| `post.tags` | string[] | 是 | 关联标签 |
| `post.authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `post.source` | string | 否 | 来源名称，最短长度 1 |
| `post.outdated` | boolean | 否 | 是否已标记过时 |
| `post.quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `post.positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `post.negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `post.pinned` | boolean | 否 | 是否置顶 |
| `post.locked` | boolean | 否 | 是否锁定 |
| `post.updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `post.excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `post.externalUrl` | string (uri) | 否 | 外部原文链接 |
| `post.highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `post.authorName` | string | 否 | 作者显示名，最短长度 1 |
| `post.recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `post.externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `post.myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `post.featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `source` | string | 是 | 来源名称，最短长度 1 |
| `outdated` | boolean | 是 | 是否已标记过时 |
| `corrections` | object[] | 是 | 勘误记录 |
| `corrections[].appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `corrections[].note` | string | 是 | 勘误说明，最短长度 1 |
| `corrections[].recordedAt` | string (date-time) | 是 | 登记时间 |
| `originalPath` | string | 是 | 站内原讨论的相对路径，打开时再次核验可见性，最短长度 1 |

**响应示例**

```json
{
  "post": {
    "id": "1",
    "title": "升级案例",
    "kind": "article",
    "boardId": "3",
    "publishedAt": "2026-12-17T00:00:00Z",
    "tags": [
      "数据库"
    ]
  },
  "source": "站内",
  "outdated": false,
  "corrections": [],
  "originalPath": "/posts/1"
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

<a id="op-reorder"></a>

## 调整目录顺序 · `reorder`

`PUT /api/v1/topics/{topicId}/order`　·　需要登录

UC-14。管理员提交完整有序列表，原子调整。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `topicId` | 路径 | string | 是 | 专题编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Order`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `postIds` | string[] | 是 | 按新顺序排列的帖子编号，元素不可重复 |

### 请求示例

```http
PUT /api/v1/topics/9/order HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "postIds": [
    "51",
    "1"
  ]
}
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

<a id="op-knowledge"></a>

## 知识详情 · `knowledge`

`GET /api/v1/knowledge/{postId}`　·　允许匿名访问，登录后按会话权限处理

UC-15。可读原帖的出处、勘误、版本信息和原讨论入口。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/knowledge/1 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `KnowledgeItem`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `post` | PostSummary | 是 | 原帖摘要 |
| `post.id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `post.title` | string | 是 | 标题，最短长度 1 |
| `post.kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `post.boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `post.publishedAt` | string (date-time) | 是 | 发布时间 |
| `post.tags` | string[] | 是 | 关联标签 |
| `post.authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `post.source` | string | 否 | 来源名称，最短长度 1 |
| `post.outdated` | boolean | 否 | 是否已标记过时 |
| `post.quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `post.positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `post.negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `post.pinned` | boolean | 否 | 是否置顶 |
| `post.locked` | boolean | 否 | 是否锁定 |
| `post.updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `post.excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `post.externalUrl` | string (uri) | 否 | 外部原文链接 |
| `post.highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `post.authorName` | string | 否 | 作者显示名，最短长度 1 |
| `post.recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `post.externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `post.myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `post.featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `source` | string | 是 | 来源名称，最短长度 1 |
| `outdated` | boolean | 是 | 是否已标记过时 |
| `corrections` | object[] | 是 | 勘误记录 |
| `corrections[].appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `corrections[].note` | string | 是 | 勘误说明，最短长度 1 |
| `corrections[].recordedAt` | string (date-time) | 是 | 登记时间 |
| `originalPath` | string | 是 | 站内原讨论的相对路径，打开时再次核验可见性，最短长度 1 |

**响应示例**

```json
{
  "post": {
    "id": "1",
    "title": "升级案例",
    "kind": "article",
    "boardId": "3",
    "publishedAt": "2026-12-17T00:00:00Z",
    "tags": [
      "数据库"
    ]
  },
  "source": "站内",
  "outdated": true,
  "corrections": [
    {
      "appliesTo": "v2",
      "note": "该选项已变更",
      "recordedAt": "2026-12-17T10:00:00Z"
    }
  ],
  "originalPath": "/posts/1"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-correct"></a>

## 补充勘误并设置过时状态 · `correct`

`POST /api/v1/knowledge/{postId}/corrections`　·　需要登录

UC-15。管理员追加记录，保留既有说明。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `postId` | 路径 | string | 是 | 帖子编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Correction`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `note` | string | 是 | 勘误说明，最短长度 1 |
| `outdated` | boolean | 是 | 是否已标记过时 |

### 请求示例

```http
POST /api/v1/knowledge/1/corrections HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "appliesTo": "v2",
  "note": "该选项已变更",
  "outdated": true
}
```

### 成功响应 · 200 · `KnowledgeItem`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `post` | PostSummary | 是 | 原帖摘要 |
| `post.id` | string | 是 | 原帖编号，正整数的十进制字符串 |
| `post.title` | string | 是 | 标题，最短长度 1 |
| `post.kind` | string | 是 | 帖子类型，可选值 `article`、`discussion`、`question`、`external` |
| `post.boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `post.publishedAt` | string (date-time) | 是 | 发布时间 |
| `post.tags` | string[] | 是 | 关联标签 |
| `post.authorId` | string | 否 | 作者编号，正整数的十进制字符串 |
| `post.source` | string | 否 | 来源名称，最短长度 1 |
| `post.outdated` | boolean | 否 | 是否已标记过时 |
| `post.quality` | string | 否 | 推荐状态，可选值 `normal`、`candidate`、`featured`、`downranked` |
| `post.positiveVotes` | integer | 否 | 有效正评数，最小值 0 |
| `post.negativeVotes` | integer | 否 | 有效低评数，最小值 0 |
| `post.pinned` | boolean | 否 | 是否置顶 |
| `post.locked` | boolean | 否 | 是否锁定 |
| `post.updatedAt` | string (date-time) | 否 | 最后修改时间 |
| `post.excerpt` | string | 否 | 内容摘要，最短长度 1 |
| `post.externalUrl` | string (uri) | 否 | 外部原文链接 |
| `post.highTrustPositiveVotes` | integer | 否 | 高信誉成员有效正评数，最小值 0 |
| `post.authorName` | string | 否 | 作者显示名，最短长度 1 |
| `post.recommendedBy` | string | 否 | 推荐人，最短长度 1 |
| `post.externalAuthor` | string | 否 | 原文作者，最短长度 1 |
| `post.myFilter` | boolean | 否 | 本人是否已过滤该帖 |
| `post.featureReason` | string | 否 | 当前精选的公开入选理由。恢复精选沿用原批准理由，缺少可靠公开记录时省略，最短长度 1 |
| `source` | string | 是 | 来源名称，最短长度 1 |
| `outdated` | boolean | 是 | 是否已标记过时 |
| `corrections` | object[] | 是 | 勘误记录 |
| `corrections[].appliesTo` | string | 是 | 适用版本或范围，最短长度 1 |
| `corrections[].note` | string | 是 | 勘误说明，最短长度 1 |
| `corrections[].recordedAt` | string (date-time) | 是 | 登记时间 |
| `originalPath` | string | 是 | 站内原讨论的相对路径，打开时再次核验可见性，最短长度 1 |

**响应示例**

```json
{
  "post": {
    "id": "1",
    "title": "升级案例",
    "kind": "article",
    "boardId": "3",
    "publishedAt": "2026-12-17T00:00:00Z",
    "tags": [
      "数据库"
    ]
  },
  "source": "站内",
  "outdated": true,
  "corrections": [
    {
      "appliesTo": "v2",
      "note": "该选项已变更",
      "recordedAt": "2026-12-17T10:00:00Z"
    }
  ],
  "originalPath": "/posts/1"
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
