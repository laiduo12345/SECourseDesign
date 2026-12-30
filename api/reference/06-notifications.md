# 通知与运营 · 5 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`inbox`](#op-inbox) | `GET /inbox` | 本人收件箱 | UC-20 |
| [`noticeAction`](#op-noticeaction) | `POST /inbox/actions` | 已读与归档 | UC-20 |
| [`announce`](#op-announce) | `POST /announcements` | 发系统公告 | UC-20 |
| [`audit`](#op-audit) | `GET /audit` | 检索审计记录 | UC-21 |
| [`stats`](#op-stats) | `GET /stats` | 查看运营统计 | UC-21 |

<a id="op-inbox"></a>

## 本人收件箱 · `inbox`

`GET /api/v1/inbox`　·　需要登录

UC-20。接收人取自会话，查看归档需显式选择。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `archived` | 查询 | boolean | 否 | 是否归档，默认值 False |
| `unreadOnly` | 查询 | boolean | 否 | 在游标分页前仅保留未读消息，默认值 False |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/inbox?archived=false&unreadOnly=false&limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `Inbox`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].eventKey` | string | 是 | 事件唯一标识，最短长度 1 |
| `items[].kind` | string | 是 | 类型，最短长度 1 |
| `items[].deliveredAt` | string (date-time) | 是 | 投递时间 |
| `items[].read` | boolean | 是 | 是否已读 |
| `items[].archived` | boolean | 是 | 是否归档 |
| `items[].objectKey` | string | 否 | 对应业务对象标识，最短长度 1 |
| `items[].postId` | string | 否 | 当前公开帖子编号，不可见时省略，正整数的十进制字符串 |
| `items[].postTitle` | string | 否 | 消息对应的当前公开帖子标题，不可见时省略 |
| `items[].message` | string | 否 | 可向用户展示的说明，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |
| `unread` | integer | 是 | 未读消息总数，最小值 0 |
| `total` | integer | 否 | 当前筛选下的消息总数，不受游标影响，最小值 0 |

**响应示例**

```json
{
  "unread": 1,
  "items": [
    {
      "eventKey": "reply/101",
      "kind": "reply",
      "deliveredAt": "2026-12-17T10:00:00Z",
      "read": false,
      "archived": false,
      "objectKey": "post/51",
      "message": "你的帖子收到了一条新回复。"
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

<a id="op-noticeaction"></a>

## 已读与归档 · `noticeAction`

`POST /api/v1/inbox/actions`　·　需要登录

UC-20。只操作自己的收件记录，全部已读以事务快照为准。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `NoticeAction`**　必填

请求体须符合且仅符合一个方案，必填字段按所选方案判断。

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| 方案 1 · `eventKey` | string | 是 | 事件唯一标识，最短长度 1 |
| 方案 1 · `action` | string | 是 | 执行的动作，可选值 `read`、`archive`、`unarchive` |
| 方案 2 · `action` | string | 是 | 执行的动作，可选值 `read_all` |

### 请求示例

```http
POST /api/v1/inbox/actions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "eventKey": "reply/101",
  "action": "read"
}
```

**另一种请求体**

```json
{
  "action": "read_all"
}
```

### 成功响应 · 200 · `Unread`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `unread` | integer | 是 | 未读消息总数，最小值 0 |

**响应示例**

```json
{
  "unread": 0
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

<a id="op-announce"></a>

## 发系统公告 · `announce`

`POST /api/v1/announcements`　·　需要登录

UC-20。限管理员，重放沿用事件标识。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Notice`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `title` | string | 是 | 标题，最短长度 1 |
| `body` | string | 是 | 正文，最短长度 1 |

### 请求示例

```http
POST /api/v1/announcements HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "title": "社区维护通知",
  "body": "本周六凌晨将进行例行维护。"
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

<a id="op-audit"></a>

## 检索审计记录 · `audit`

`GET /api/v1/audit`　·　需要登录

UC-21。管理员按目标和操作者或任务追查，不开放编辑。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `targetKey` | 查询 | string | 否 | 被操作对象标识，最短长度 1 |
| `taskKey` | 查询 | string | 否 | 执行任务标识，最短长度 1 |
| `operatorId` | 查询 | string | 否 | 操作成员编号，正整数的十进制字符串 |
| `from` | 查询 | string (date-time) | 否 | 起始时间 |
| `to` | 查询 | string (date-time) | 否 | 结束时间 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/audit?targetKey=post%2F51&from=2026-12-17T09%3A15%3A00Z&to=2026-12-17T11%3A00%3A00Z&limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `AuditPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 人工操作标明经办人，自动操作标明任务号。审核目标使用 candidate/{id}，关联批次见候选 inputs |
| `items[].auditId` | string | 是 | 审计记录编号，正整数的十进制字符串 |
| `items[].targetKey` | string | 是 | 被操作对象标识，最短长度 1 |
| `items[].operatorId` | string | 否 | 操作成员编号，正整数的十进制字符串 |
| `items[].taskKey` | string | 否 | 执行任务标识，最短长度 1 |
| `items[].action` | string | 是 | 执行的动作，最短长度 1 |
| `items[].reason` | string | 是 | 操作或处理原因，最短长度 1 |
| `items[].before` | object | 是 | 变更前的状态 |
| `items[].after` | object | 是 | 变更后的状态 |
| `items[].occurredAt` | string (date-time) | 是 | 发生时间 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "auditId": "71",
      "targetKey": "post/51",
      "operatorId": "25",
      "action": "hide_post",
      "reason": "核实包含无关推广内容。",
      "before": {
        "visibility": "public"
      },
      "after": {
        "visibility": "hidden"
      },
      "occurredAt": "2026-12-17T10:00:00Z"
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

<a id="op-stats"></a>

## 查看运营统计 · `stats`

`GET /api/v1/stats`　·　需要登录

UC-21。管理员按时间区间查询，可按相同时段查案件、采集与审计。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `from` | 查询 | string (date-time) | 否 | 起始时间 |
| `to` | 查询 | string (date-time) | 否 | 结束时间 |

无请求体。

### 请求示例

```http
GET /api/v1/stats?from=2026-12-17T09%3A15%3A00Z&to=2026-12-17T11%3A00%3A00Z HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `Stats`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `qualityCounts` | object | 是 | 按推荐状态统计的帖子数 |
| `qualityCounts.normal` | integer | 是 | 常规帖数，最小值 0 |
| `qualityCounts.candidate` | integer | 是 | 候选帖数，最小值 0 |
| `qualityCounts.featured` | integer | 是 | 精选帖数，最小值 0 |
| `qualityCounts.downranked` | integer | 是 | 降权帖数，最小值 0 |
| `reportsClosed` | integer | 是 | 已结案数，最小值 0 |
| `harvest` | object | 是 | 采集统计 |
| `harvest.added` | integer | 是 | 新增条目数，最小值 0 |
| `harvest.duplicates` | integer | 是 | 已有关联条目数，最小值 0 |
| `harvest.failed` | integer | 是 | 失败数，最小值 0 |
| `harvest.pending` | integer | 是 | 待审核数，最小值 0 |

**响应示例**

```json
{
  "qualityCounts": {
    "normal": 124,
    "candidate": 5,
    "featured": 9,
    "downranked": 2
  },
  "reportsClosed": 6,
  "harvest": {
    "added": 12,
    "duplicates": 5,
    "failed": 1,
    "pending": 2
  }
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
