# 身份与个人空间 · 14 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`session`](#op-session) | `GET /session` | 会话与防伪令牌 | UC-01、22 |
| [`login`](#op-login) | `POST /session` | 登录 | UC-01 |
| [`logout`](#op-logout) | `DELETE /session` | 退出 | UC-01 |
| [`register`](#op-register) | `POST /members` | 注册 | UC-01 |
| [`profile`](#op-profile) | `GET /members/{memberId}` | 公开个人主页 | UC-02 |
| [`editProfile`](#op-editprofile) | `PUT /me/profile` | 修改本人资料 | UC-02 |
| [`bookmarks`](#op-bookmarks) | `GET /me/bookmarks` | 本人收藏 | UC-03 |
| [`bookmark`](#op-bookmark) | `PUT /me/bookmarks/{postId}` | 收藏 | UC-03、11 |
| [`unbookmark`](#op-unbookmark) | `DELETE /me/bookmarks/{postId}` | 取消收藏 | UC-03 |
| [`follows`](#op-follows) | `GET /me/follows` | 本人关注 | UC-03 |
| [`follow`](#op-follow) | `PUT /me/follows/{kind}/{targetId}` | 关注目标 | UC-03 |
| [`unfollow`](#op-unfollow) | `DELETE /me/follows/{kind}/{targetId}` | 取消关注 | UC-03 |
| [`history`](#op-history) | `GET /me/history` | 最近阅读 | UC-03 |
| [`clearHistory`](#op-clearhistory) | `DELETE /me/history` | 清空本人历史 | UC-03 |

<a id="op-session"></a>

## 会话与防伪令牌 · `session`

`GET /api/v1/session`　·　允许匿名访问，登录后按会话权限处理

UC-01、22。游客只获防伪令牌，登录后可查看本人的会话摘要。

### 请求参数

无必填请求参数。

无请求体。

### 请求示例

```http
GET /api/v1/session HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `Session`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `csrfToken` | string | 是 | 防伪令牌，登录后轮换，最短长度 1 |
| `memberId` | string | 否 | 成员编号，正整数的十进制字符串 |
| `roles` | string[] | 否 | 当前会话拥有的角色 |
| `grantedBoards` | string[] | 否 | 授权管理的板块编号 |
| `expiresAt` | string (date-time) | 否 | 会话到期时间 |

**响应示例**

```json
{
  "csrfToken": "demo-csrf-value"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-login"></a>

## 登录 · `login`

`POST /api/v1/session`　·　允许匿名访问，登录后按会话权限处理

UC-01。成功时设置 HttpOnly、Secure、SameSite 会话 Cookie 并轮换防伪令牌，错误凭据拒绝登录。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |

**JSON 请求体 · `Credentials`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `login` | string | 是 | 登录名，最短长度 1 |
| `password` | string | 是 | 登录口令，仅供写入，最短长度 1 |

### 请求示例

```http
POST /api/v1/session HTTP/1.1
Host: community.example.org
X-CSRF-Token: demo-csrf-value
Content-Type: application/json

{
  "login": "demo_user",
  "password": "example-only-123!"
}
```

### 成功响应 · 200 · `Session`

响应头 `Set-Cookie: df_session=demo-session; Path=/; HttpOnly; Secure; SameSite=Lax`。轮换后的安全会话 Cookie

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `csrfToken` | string | 是 | 防伪令牌，登录后轮换，最短长度 1 |
| `memberId` | string | 否 | 成员编号，正整数的十进制字符串 |
| `roles` | string[] | 否 | 当前会话拥有的角色 |
| `grantedBoards` | string[] | 否 | 授权管理的板块编号 |
| `expiresAt` | string (date-time) | 否 | 会话到期时间 |

**响应示例**

```json
{
  "csrfToken": "demo-renewed-csrf",
  "memberId": "12",
  "roles": [
    "member"
  ],
  "expiresAt": "2026-12-18T10:00:00Z"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 登录名或口令错误 | `{"code": "INVALID_CREDENTIALS", "message": "登录名或口令错误。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |

<a id="op-logout"></a>

## 退出 · `logout`

`DELETE /api/v1/session`　·　需要登录

UC-01。撤销服务端会话并清除 Cookie。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |

无请求体。

### 请求示例

```http
DELETE /api/v1/session HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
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
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-register"></a>

## 注册 · `register`

`POST /api/v1/members`　·　允许匿名访问，登录后按会话权限处理

UC-01。重复账号返回 409。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |

**JSON 请求体 · `Credentials`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `login` | string | 是 | 登录名，最短长度 1 |
| `password` | string | 是 | 登录口令，仅供写入，最短长度 1 |

### 请求示例

```http
POST /api/v1/members HTTP/1.1
Host: community.example.org
X-CSRF-Token: demo-csrf-value
Content-Type: application/json

{
  "login": "demo_user",
  "password": "example-only-123!"
}
```

### 成功响应 · 201 · `Register`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `memberId` | string | 是 | 成员编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "memberId": "12"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 409 | 登录名已被使用 | `{"code": "LOGIN_TAKEN", "message": "登录名已被使用。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 429 | 超额，返回最早可重试时刻 | `{"code": "RATE_LIMITED", "message": "请求超出额度，请稍后再试。", "retryAt": "2026-12-17T10:10:00Z"}` |

<a id="op-profile"></a>

## 公开个人主页 · `profile`

`GET /api/v1/members/{memberId}`　·　允许匿名访问，登录后按会话权限处理

UC-02。仅展示可公开贡献，作品用 posts 的 authorId 筛选。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `memberId` | 路径 | string | 是 | 成员编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/members/12 HTTP/1.1
Host: community.example.org
```

### 成功响应 · 200 · `Profile`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `memberId` | string | 是 | 成员编号，正整数的十进制字符串 |
| `profile` | ProfileInput | 是 | 公开个人资料 |
| `profile.nickname` | string | 是 | 公开昵称，最短长度 1 |
| `profile.avatarUrl` | string | 否 | 头像链接 |
| `profile.bio` | string | 否 | 个人简介 |
| `profile.techStack` | string | 否 | 技术栈 |
| `publicCount` | integer | 是 | 公开贡献数，最小值 0 |
| `eligibleForNomination` | boolean | 否 | 是否满足提名条件 |
| `externalLinkAllowed` | boolean | 否 | 是否允许提交外链 |

**响应示例**

```json
{
  "memberId": "12",
  "profile": {
    "nickname": "林舟",
    "techStack": "Python / SQL",
    "bio": "关注数据库性能与可靠性。"
  },
  "publicCount": 6
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-editprofile"></a>

## 修改本人资料 · `editProfile`

`PUT /api/v1/me/profile`　·　需要登录

UC-02。主体来自会话。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `ProfileInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `nickname` | string | 是 | 公开昵称，最短长度 1 |
| `avatarUrl` | string | 否 | 头像链接 |
| `bio` | string | 否 | 个人简介 |
| `techStack` | string | 否 | 技术栈 |

### 请求示例

```http
PUT /api/v1/me/profile HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "nickname": "林舟",
  "techStack": "Python / SQL",
  "bio": "关注数据库性能与可靠性。"
}
```

### 成功响应 · 200 · `Profile`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `memberId` | string | 是 | 成员编号，正整数的十进制字符串 |
| `profile` | ProfileInput | 是 | 公开个人资料 |
| `profile.nickname` | string | 是 | 公开昵称，最短长度 1 |
| `profile.avatarUrl` | string | 否 | 头像链接 |
| `profile.bio` | string | 否 | 个人简介 |
| `profile.techStack` | string | 否 | 技术栈 |
| `publicCount` | integer | 是 | 公开贡献数，最小值 0 |
| `eligibleForNomination` | boolean | 否 | 是否满足提名条件 |
| `externalLinkAllowed` | boolean | 否 | 是否允许提交外链 |

**响应示例**

```json
{
  "memberId": "12",
  "profile": {
    "nickname": "林舟",
    "techStack": "Python / SQL",
    "bio": "关注数据库性能与可靠性。"
  },
  "publicCount": 6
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

<a id="op-bookmarks"></a>

## 本人收藏 · `bookmarks`

`GET /api/v1/me/bookmarks`　·　需要登录

UC-03。按收藏时间倒序，只返回可读内容。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/me/bookmarks?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `BookmarksPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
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

<a id="op-bookmark"></a>

## 收藏 · `bookmark`

`PUT /api/v1/me/bookmarks/{postId}`　·　需要登录

UC-03、11。重复收藏只保留一条。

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
PUT /api/v1/me/bookmarks/51 HTTP/1.1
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

<a id="op-unbookmark"></a>

## 取消收藏 · `unbookmark`

`DELETE /api/v1/me/bookmarks/{postId}`　·　需要登录

UC-03。重复取消不报错。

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
DELETE /api/v1/me/bookmarks/51 HTTP/1.1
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

<a id="op-follows"></a>

## 本人关注 · `follows`

`GET /api/v1/me/follows`　·　需要登录

UC-03。以类型和目标 ID 区分。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/me/follows?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `FollowsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].kind` | string | 是 | 类型，可选值 `author`、`tag`、`source` |
| `items[].targetId` | string | 是 | 关注目标编号，正整数的十进制字符串 |
| `items[].name` | string | 是 | 显示名称，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "kind": "author",
      "targetId": "25",
      "name": "苏雨"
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

<a id="op-follow"></a>

## 关注目标 · `follow`

`PUT /api/v1/me/follows/{kind}/{targetId}`　·　需要登录

UC-03。按作者、标签、来源分别去重。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `kind` | 路径 | string | 是 | 类型，可选值 `author`、`tag`、`source` |
| `targetId` | 路径 | string | 是 | 关注目标编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
PUT /api/v1/me/follows/author/25 HTTP/1.1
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

<a id="op-unfollow"></a>

## 取消关注 · `unfollow`

`DELETE /api/v1/me/follows/{kind}/{targetId}`　·　需要登录

UC-03。关注流仍展示其他订阅命中的同一帖子。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `kind` | 路径 | string | 是 | 类型，可选值 `author`、`tag`、`source` |
| `targetId` | 路径 | string | 是 | 关注目标编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
DELETE /api/v1/me/follows/author/25 HTTP/1.1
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

<a id="op-history"></a>

## 最近阅读 · `history`

`GET /api/v1/me/history`　·　需要登录

UC-03。只记成功打开的帖子，按最近阅读时间倒序。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/me/history?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `HistoryPage`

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
| `items[].lastSeenAt` | string (date-time) | 是 | 最近一次阅读时间 |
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
      "lastSeenAt": "2026-12-17T10:00:00Z"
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

<a id="op-clearhistory"></a>

## 清空本人历史 · `clearHistory`

`DELETE /api/v1/me/history`　·　需要登录

UC-03。只操作当前会话账号。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
DELETE /api/v1/me/history HTTP/1.1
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
