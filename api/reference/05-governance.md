# 社区治理 · 10 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`reviewVote`](#op-reviewvote) | `POST /vote-submissions/{submissionId}/review` | 复核具体票 | UC-19 |
| [`report`](#op-report) | `POST /reports` | 举报帖子或回复 | UC-17 |
| [`reports`](#op-reports) | `GET /reports` | 核实队列 | UC-17 |
| [`closeReport`](#op-closereport) | `POST /reports/{reportId}/closure` | 处理举报 | UC-17 |
| [`restore`](#op-restore) | `POST /moderation-decisions/{decisionId}/restoration` | 复核恢复 | UC-18 |
| [`reportStatus`](#op-reportstatus) | `GET /reports/{reportId}` | 本人举报进度 | UC-17 |
| [`handle`](#op-handle) | `PUT /reports/{reportId}/handling` | 开始核实、移交或接手 | UC-17 |
| [`direct`](#op-direct) | `POST /moderation-decisions` | 直接版务 | UC-18 |
| [`restrict`](#op-restrict) | `POST /members/{memberId}/restrictions` | 施加账号限制 | UC-18、19 |
| [`roles`](#op-roles) | `PUT /members/{memberId}/roles` | 设置角色和版主管辖 | UC-18、22 |

<a id="op-reviewvote"></a>

## 复核具体票 · `reviewVote`

`POST /api/v1/vote-submissions/{submissionId}/review`　·　需要登录

UC-19。限管理员，撤回或被替换的旧票只返回状态。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `submissionId` | 路径 | string | 是 | 单次评价提交编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Review`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `action` | string | 是 | 执行的动作，可选值 `confirm`、`exclude` |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/vote-submissions/81/review HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "confirm",
  "reason": "已核对，评价来自独立阅读者。"
}
```

### 成功响应 · 200 · `VoteResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `direction` | string | 否 | 仅返回本人当前选择。个人票保留方向，未投或撤回时省略，withdraw 仅用于写请求，可选值 `positive`、`negative` |
| `submissionId` | string | 否 | 单次评价提交编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `personal`、`pending`、`effective`、`excluded`、`inactive`、`none` |
| `acceptedAt` | string (date-time) | 否 | 服务端受理时间 |

**响应示例**

```json
{
  "submissionId": "81",
  "direction": "positive",
  "status": "effective",
  "acceptedAt": "2026-12-17T10:00:00Z"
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

<a id="op-report"></a>

## 举报帖子或回复 · `report`

`POST /api/v1/reports`　·　需要登录

UC-17。仅能举报当前可见的一个目标。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Report`**　必填

请求体须符合且仅符合一个方案，必填字段按所选方案判断。

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| 方案 1 · `postId` | string | 是 | 帖子编号，正整数的十进制字符串 |
| 方案 1 · `category` | string | 是 | 举报类别，最短长度 1 |
| 方案 1 · `description` | string | 是 | 举报说明，最短长度 1 |
| 方案 2 · `commentId` | string | 是 | 评论或回复编号，正整数的十进制字符串 |
| 方案 2 · `category` | string | 是 | 举报类别，最短长度 1 |
| 方案 2 · `description` | string | 是 | 举报说明，最短长度 1 |

### 请求示例

```http
POST /api/v1/reports HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "postId": "51",
  "category": "spam",
  "description": "文末有与讨论无关的推广链接。"
}
```

**另一种请求体**

```json
{
  "commentId": "101",
  "category": "spam",
  "description": "回复中有无关广告。"
}
```

### 成功响应 · 201 · `ReportResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reportId` | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `accepted`、`verifying`、`escalated`、`closed` |
| `handlerId` | string | 否 | 当前核实人或结案人编号，仅向有权审核人员显示，移交待接手时省略，正整数的十进制字符串 |
| `takenOver` | boolean | 否 | 已由管理员接手且仍在核实，仅向有权审核人员返回 true。结案时接手人须仍有管理员权限 |
| `decision` | DecisionResult | 否 | 可见的处置决定 |
| `decision.decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `decision.action` | string | 是 | 执行的动作，最短长度 1 |
| `decision.decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `decision.reason` | string | 否 | 操作或处理原因，最短长度 1 |
| `resolution` | string | 否 | 结案说明，最短长度 1 |

**响应示例**

```json
{
  "reportId": "31",
  "status": "accepted"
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

<a id="op-reports"></a>

## 核实队列 · `reports`

`GET /api/v1/reports`　·　需要登录

UC-17。按板块权限、优先级筛选。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `boardId` | 查询 | string | 否 | 板块编号，正整数的十进制字符串 |
| `status` | 查询 | string | 否 | 当前处理状态，可选值 `accepted`、`verifying`、`escalated`、`closed` |
| `closed` | 查询 | boolean | 否 | 按是否结案筛选，省略时包含全部状态 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |
| `from` | 查询 | string (date-time) | 否 | 起始时间 |
| `to` | 查询 | string (date-time) | 否 | 结束时间 |

无请求体。

### 请求示例

```http
GET /api/v1/reports?boardId=3&closed=false&limit=20&from=2026-12-17T09%3A15%3A00Z&to=2026-12-17T11%3A00%3A00Z HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `ReportsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `pendingCount` | integer | 否 | 当前权限与筛选范围内未结案件数，不受 closed 与游标影响，最小值 0 |
| `closedCount` | integer | 否 | 当前权限与筛选范围内已结案件数，不受 closed 与游标影响，最小值 0 |
| `items` | object[] | 是 | 条目列表 |
| `items[].report` | ReportResult | 是 | 举报案件 |
| `items[].report.reportId` | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `items[].report.status` | string | 是 | 当前处理状态，可选值 `accepted`、`verifying`、`escalated`、`closed` |
| `items[].report.handlerId` | string | 否 | 当前核实人或结案人编号，仅向有权审核人员显示，移交待接手时省略，正整数的十进制字符串 |
| `items[].report.takenOver` | boolean | 否 | 已由管理员接手且仍在核实，仅向有权审核人员返回 true。结案时接手人须仍有管理员权限 |
| `items[].report.decision` | DecisionResult | 否 | 可见的处置决定 |
| `items[].report.decision.decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `items[].report.decision.action` | string | 是 | 执行的动作，最短长度 1 |
| `items[].report.decision.decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `items[].report.decision.reason` | string | 否 | 操作或处理原因，最短长度 1 |
| `items[].report.resolution` | string | 否 | 结案说明，最短长度 1 |
| `items[].target` | Report | 是 | 被举报对象及说明 |
| 方案 1 · `items[].target.postId` | string | 是 | 帖子编号，正整数的十进制字符串 |
| 方案 1 · `items[].target.category` | string | 是 | 举报类别，最短长度 1 |
| 方案 1 · `items[].target.description` | string | 是 | 举报说明，最短长度 1 |
| 方案 2 · `items[].target.commentId` | string | 是 | 评论或回复编号，正整数的十进制字符串 |
| 方案 2 · `items[].target.category` | string | 是 | 举报类别，最短长度 1 |
| 方案 2 · `items[].target.description` | string | 是 | 举报说明，最短长度 1 |
| `items[].evidence` | string | 是 | 核实证据，最短长度 1 |
| `items[].priority` | integer | 是 | 处理优先级 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "report": {
        "reportId": "31",
        "status": "accepted"
      },
      "target": {
        "postId": "51",
        "category": "spam",
        "description": "文末有与讨论无关的推广链接。"
      },
      "evidence": "正文末段包含跳转广告。",
      "priority": 1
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

<a id="op-closereport"></a>

## 处理举报 · `closeReport`

`POST /api/v1/reports/{reportId}/closure`　·　需要登录

UC-17。限授权版主或管理员，复验目标和动作权限。移交案件仅限接手人以当前管理员身份结案。仅首次有效结案生效。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `reportId` | 路径 | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `CloseReport`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `action` | string | 是 | 执行的动作，可选值 `dismiss`、`hide_post`、`hide_comment`、`withdraw`、`delete`、`lock`、`unpin` |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/reports/31/closure HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "hide_post",
  "reason": "核实包含无关推广内容。"
}
```

### 成功响应 · 200 · `DecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `action` | string | 是 | 执行的动作，最短长度 1 |
| `decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `reason` | string | 否 | 操作或处理原因，最短长度 1 |

**响应示例**

```json
{
  "decisionId": "41",
  "decidedAt": "2026-12-17T10:00:00Z",
  "action": "hide_post",
  "reason": "核实包含无关推广内容。"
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

<a id="op-restore"></a>

## 复核恢复 · `restore`

`POST /api/v1/moderation-decisions/{decisionId}/restoration`　·　需要登录

UC-18。按板块及动作核权，锁定目标并核对原决定仍是该对象当前生效的隐藏或下架决定。用新请求引用旧决定、不同对象或已删除内容时拒绝恢复，状态冲突返回 409。成功时保留原结案并追加恢复决定。相同请求重放只返回原回执，不重做恢复。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `decisionId` | 路径 | string | 是 | 决定编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Restore`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/moderation-decisions/41/restoration HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "reason": "复核原文后确认属于技术资料引用。"
}
```

### 成功响应 · 200 · `DecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `action` | string | 是 | 执行的动作，最短长度 1 |
| `decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `reason` | string | 否 | 操作或处理原因，最短长度 1 |

**响应示例**

```json
{
  "decisionId": "45",
  "decidedAt": "2026-12-17T10:00:00Z",
  "action": "restore",
  "reason": "复核原文后确认属于技术资料引用。"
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

<a id="op-reportstatus"></a>

## 本人举报进度 · `reportStatus`

`GET /api/v1/reports/{reportId}`　·　需要登录

UC-17。限举报人和有权审核人员，举报人仅见对应的处置结论。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `reportId` | 路径 | string | 是 | 举报案件编号，正整数的十进制字符串 |

无请求体。

### 请求示例

```http
GET /api/v1/reports/31 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `ReportResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reportId` | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `accepted`、`verifying`、`escalated`、`closed` |
| `handlerId` | string | 否 | 当前核实人或结案人编号，仅向有权审核人员显示，移交待接手时省略，正整数的十进制字符串 |
| `takenOver` | boolean | 否 | 已由管理员接手且仍在核实，仅向有权审核人员返回 true。结案时接手人须仍有管理员权限 |
| `decision` | DecisionResult | 否 | 可见的处置决定 |
| `decision.decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `decision.action` | string | 是 | 执行的动作，最短长度 1 |
| `decision.decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `decision.reason` | string | 否 | 操作或处理原因，最短长度 1 |
| `resolution` | string | 否 | 结案说明，最短长度 1 |

**响应示例**

```json
{
  "reportId": "31",
  "status": "accepted"
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-handle"></a>

## 开始核实、移交或接手 · `handle`

`PUT /api/v1/reports/{reportId}/handling`　·　需要登录

UC-17。超出管辖只可移交，管理员接手移交案件。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `reportId` | 路径 | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `ReportStep`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `action` | string | 是 | 执行的动作，可选值 `verify`、`escalate`、`take_over` |

### 请求示例

```http
PUT /api/v1/reports/31/handling HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "verify"
}
```

### 成功响应 · 200 · `ReportResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reportId` | string | 是 | 举报案件编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `accepted`、`verifying`、`escalated`、`closed` |
| `handlerId` | string | 否 | 当前核实人或结案人编号，仅向有权审核人员显示，移交待接手时省略，正整数的十进制字符串 |
| `takenOver` | boolean | 否 | 已由管理员接手且仍在核实，仅向有权审核人员返回 true。结案时接手人须仍有管理员权限 |
| `decision` | DecisionResult | 否 | 可见的处置决定 |
| `decision.decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `decision.action` | string | 是 | 执行的动作，最短长度 1 |
| `decision.decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `decision.reason` | string | 否 | 操作或处理原因，最短长度 1 |
| `resolution` | string | 否 | 结案说明，最短长度 1 |

**响应示例**

```json
{
  "reportId": "31",
  "status": "verifying"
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

<a id="op-direct"></a>

## 直接版务 · `direct`

`POST /api/v1/moderation-decisions`　·　需要登录

UC-18。版主仅限授权板块的允许动作，管理员全站处置。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Direct`**　必填

请求体须符合且仅符合一个方案，必填字段按所选方案判断。

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| 方案 1 · `postId` | string | 是 | 帖子编号，正整数的十进制字符串 |
| 方案 1 · `action` | string | 是 | 执行的动作，可选值 `hide_post`、`withdraw`、`delete`、`lock`、`unlock`、`pin`、`unpin`、`nominate`、`feature` |
| 方案 1 · `reason` | string | 是 | 须填写具体理由。feature 的理由将作为公开入选理由，请勿填写内部信息，最短长度 1 |
| 方案 2 · `commentId` | string | 是 | 评论或回复编号，正整数的十进制字符串 |
| 方案 2 · `action` | string | 是 | 执行的动作，可选值 `hide_comment` |
| 方案 2 · `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/moderation-decisions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "postId": "51",
  "action": "hide_post",
  "reason": "核实包含无关推广内容。"
}
```

**另一种请求体**

```json
{
  "commentId": "101",
  "action": "hide_comment",
  "reason": "核实为无关广告。"
}
```

### 成功响应 · 200 · `DecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `action` | string | 是 | 执行的动作，最短长度 1 |
| `decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `reason` | string | 否 | 操作或处理原因，最短长度 1 |

**响应示例**

```json
{
  "decisionId": "41",
  "decidedAt": "2026-12-17T10:00:00Z",
  "action": "hide_post",
  "reason": "核实包含无关推广内容。"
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

<a id="op-restrict"></a>

## 施加账号限制 · `restrict`

`POST /api/v1/members/{memberId}/restrictions`　·　需要登录

UC-18、19。限管理员，省略结束时间表示长期。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `memberId` | 路径 | string | 是 | 成员编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Restriction`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `action` | string | 是 | 执行的动作，可选值 `throttle`、`mute`、`ban` |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |
| `endsAt` | string (date-time) | 否 | 不填写表示长期 |

### 请求示例

```http
POST /api/v1/members/25/restrictions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "mute",
  "reason": "重复发布无关推广。",
  "endsAt": "2026-12-18T10:00:00Z"
}
```

### 成功响应 · 200 · `DecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `action` | string | 是 | 执行的动作，最短长度 1 |
| `decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `reason` | string | 否 | 操作或处理原因，最短长度 1 |

**响应示例**

```json
{
  "decisionId": "46",
  "decidedAt": "2026-12-17T10:00:00Z",
  "action": "mute",
  "reason": "重复发布无关推广。"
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

<a id="op-roles"></a>

## 设置角色和版主管辖 · `roles`

`PUT /api/v1/members/{memberId}/roles`　·　需要登录

UC-18、22。仅管理员，记录前后授权与理由。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `memberId` | 路径 | string | 是 | 成员编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Roles`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `roles` | string[] | 是 | 角色列表，最少元素 1，元素不可重复 |
| `boardIds` | string[] | 是 | 管辖板块编号列表，元素不可重复 |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
PUT /api/v1/members/25/roles HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "roles": [
    "member",
    "moderator"
  ],
  "boardIds": [
    "3"
  ],
  "reason": "负责数据库板块的内容审核。"
}
```

### 成功响应 · 200 · `DecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `decisionId` | string | 是 | 决定编号，正整数的十进制字符串 |
| `action` | string | 是 | 执行的动作，最短长度 1 |
| `decidedAt` | string (date-time) | 是 | 作出决定的时间 |
| `reason` | string | 否 | 操作或处理原因，最短长度 1 |

**响应示例**

```json
{
  "decisionId": "47",
  "decidedAt": "2026-12-17T10:00:00Z",
  "action": "roles",
  "reason": "负责数据库板块的内容审核。"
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
