# 采集与审核 · 14 个操作

[接口总览与通用规则](../README.md) · [OpenAPI 契约](../openapi.yaml)

以下示例使用虚构数据。字段的必填性以所在对象为准，带 `[]` 的路径表示数组元素。不同方案互斥，错误码示例仅用于说明。此文件由 `python api/generate_reference.py` 生成。

| 操作 | 方法与路径 | 用途 | 关联用例 |
| --- | --- | --- | --- |
| [`decideIntake`](#op-decideintake) | `POST /candidates/{candidateId}/decision` | 裁定待发布候选 | UC-10 |
| [`retryHarvest`](#op-retryharvest) | `POST /harvest-runs/{runId}/retry` | 恢复原采集批次 | UC-09、23 |
| [`suggestSource`](#op-suggestsource) | `POST /source-suggestions` | 建议内容源 | UC-08 |
| [`suggestions`](#op-suggestions) | `GET /source-suggestions` | 查看来源建议 | UC-08 |
| [`sources`](#op-sources) | `GET /sources` | 管理来源列表 | UC-08 |
| [`newSource`](#op-newsource) | `POST /sources` | 添加订阅源 | UC-08 |
| [`updateSource`](#op-updatesource) | `PUT /sources/{sourceId}` | 调整采集策略和启停 | UC-08 |
| [`harvest`](#op-harvest) | `POST /sources/{sourceId}/runs` | 手动采集 | UC-09、23 |
| [`runs`](#op-runs) | `GET /harvest-runs` | 逐源采集任务 | UC-09、21、23 |
| [`runItems`](#op-runitems) | `GET /harvest-runs/{runId}/items` | 追查条目回执 | UC-09、21、23 |
| [`seeds`](#op-seeds) | `POST /seed-imports` | 批量导入种子 | UC-10 |
| [`candidates`](#op-candidates) | `GET /candidates` | 候选队列及匹配依据 | UC-10 |
| [`completeCandidate`](#op-completecandidate) | `PUT /candidates/{candidateId}` | 补充候选元数据 | UC-10 |
| [`batchDecide`](#op-batchdecide) | `POST /candidate-decisions` | 批量复核 | UC-10 |

<a id="op-decideintake"></a>

## 裁定待发布候选 · `decideIntake`

`POST /api/v1/candidates/{candidateId}/decision`　·　需要登录

UC-10。限管理员。通过、退回或关联已有原文，仅首个有效决定生效，重放返回原裁定对应的主回执。通过前复查作者外链资格和匹配依据。作者失去资格或出现新的相似原文时返回 409 并保持待审，管理员应刷新队列核对。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `candidateId` | 路径 | string | 是 | 候选编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `IntakeDecision`**　必填

请求体须符合且仅符合一个方案，必填字段按所选方案判断。

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| 方案 1 · `action` | string | 是 | 执行的动作，可选值 `approve`、`return` |
| 方案 1 · `reason` | string | 是 | 须填写具体理由，最短长度 1 |
| 方案 2 · `action` | string | 是 | 执行的动作，可选值 `link` |
| 方案 2 · `resourceId` | string | 是 | 原文编号，正整数的十进制字符串 |
| 方案 2 · `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/candidates/91/decision HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "action": "link",
  "resourceId": "67",
  "reason": "核实为同篇镜像。"
}
```

**另一种请求体**

```json
{
  "action": "approve",
  "reason": "核实为独立原文，来源与署名齐全。"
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
| 409 | 请求键绑定其他内容或状态冲突 | `{"code": "IDEMPOTENCY_CONFLICT", "message": "同一请求键已绑定其他内容。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |
| 503 | 查重服务或数据库暂不可用 | `{"code": "DEDUP_UNAVAILABLE", "message": "外链查重暂不可用，请稍后重试。"}` |

<a id="op-retryharvest"></a>

## 恢复原采集批次 · `retryHarvest`

`POST /api/v1/harvest-runs/{runId}/retry`　·　需要登录

UC-09、23。限管理员。保留原批次和已有处理结果，仅补缺项。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `runId` | 路径 | string | 是 | 采集任务编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
POST /api/v1/harvest-runs/21/retry HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
```

### 成功响应 · 202 · `RunResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `runId` | string | 是 | 采集任务编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `queued`、`running`、`completed`、`failed` |

**响应示例**

```json
{
  "runId": "21",
  "status": "queued"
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

<a id="op-suggestsource"></a>

## 建议内容源 · `suggestSource`

`POST /api/v1/source-suggestions`　·　需要登录

UC-08。成员提交建议，不自动启用。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `Suggestion`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `url` | string (uri) | 是 | 建议的订阅地址，仅 HTTP(S) |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/source-suggestions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "url": "https://example.org/feed.xml",
  "reason": "每周发布可复现的工程案例。"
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

<a id="op-suggestions"></a>

## 查看来源建议 · `suggestions`

`GET /api/v1/source-suggestions`　·　需要登录

UC-08。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/source-suggestions?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `SuggestionsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].id` | string | 是 | 记录编号，正整数的十进制字符串 |
| `items[].memberId` | string | 是 | 成员编号，正整数的十进制字符串 |
| `items[].suggestion` | Suggestion | 是 | 来源建议 |
| `items[].suggestion.url` | string (uri) | 是 | 建议的订阅地址，仅 HTTP(S) |
| `items[].suggestion.reason` | string | 是 | 须填写具体理由，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "id": "19",
      "memberId": "12",
      "suggestion": {
        "url": "https://example.org/feed.xml",
        "reason": "每周发布可复现的工程案例。"
      }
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

<a id="op-sources"></a>

## 管理来源列表 · `sources`

`GET /api/v1/sources`　·　需要登录

UC-08。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/sources?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `SourcesPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | Source[] | 是 | 条目列表 |
| `items[].sourceId` | string | 是 | 内容源编号，正整数的十进制字符串 |
| `items[].config` | SourceInput | 是 | 订阅配置 |
| `items[].config.name` | string | 是 | 显示名称，最短长度 1 |
| `items[].config.feedUrl` | string (uri) | 是 | 订阅地址，仅 HTTP(S) |
| `items[].config.protocol` | string | 是 | 订阅格式，可选值 `rss`、`atom` |
| `items[].config.domain` | string | 是 | 技术领域。订阅主机由 feedUrl 解析，不据此推断板块，最短长度 1 |
| `items[].config.defaultBoardId` | string / null | 否 | 每个来源的默认板块。创建时省略为未配置，更新省略则保留，显式 null 清空。未配置时新文章转人工审核 |
| `items[].config.reputation` | integer | 是 | 来源信誉。启用 auto 的来源至少需 80 分，且板块有效、资料及质量合格、查重通过，才可自动常规发布，最小值 0，最大值 100 |
| `items[].config.intervalMinutes` | integer | 是 | 采集间隔（分钟），最小值 1，最大值 2147483647 |
| `items[].config.enabled` | boolean | 是 | 是否启用 |
| `items[].config.policy` | string | 是 | 发布前审核策略，可选值 `review`、`auto` |
| `items[].nextRunAt` | string (date-time) | 是 | 下次运行时间 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "sourceId": "8",
      "config": {
        "name": "工程周刊",
        "feedUrl": "https://example.org/feed.xml",
        "protocol": "rss",
        "domain": "数据库",
        "defaultBoardId": "3",
        "reputation": 80,
        "intervalMinutes": 60,
        "enabled": true,
        "policy": "review"
      },
      "nextRunAt": "2026-12-17T11:00:00Z"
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

<a id="op-newsource"></a>

## 添加订阅源 · `newSource`

`POST /api/v1/sources`　·　需要登录

UC-08。限管理员，新源默认人审。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `NewSource`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `name` | string | 是 | 显示名称，最短长度 1 |
| `feedUrl` | string (uri) | 是 | 订阅地址，仅 HTTP(S) |
| `protocol` | string | 是 | 订阅格式，可选值 `rss`、`atom` |
| `domain` | string | 是 | 技术领域。订阅主机由 feedUrl 解析，不据此推断板块，最短长度 1 |
| `defaultBoardId` | string / null | 否 | 每个来源的默认板块。创建时省略为未配置，更新省略则保留，显式 null 清空。未配置时新文章转人工审核 |
| `reputation` | integer | 是 | 来源信誉。启用 auto 的来源至少需 80 分，且板块有效、资料及质量合格、查重通过，才可自动常规发布，最小值 0，最大值 100 |
| `intervalMinutes` | integer | 是 | 采集间隔（分钟），最小值 1，最大值 2147483647 |
| `enabled` | boolean | 是 | 是否启用 |
| `policy` | string | 否 | 发布前审核策略，固定值 `review`，默认值 review |

### 请求示例

```http
POST /api/v1/sources HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "name": "工程周刊",
  "feedUrl": "https://example.org/feed.xml",
  "protocol": "rss",
  "domain": "数据库",
  "defaultBoardId": "3",
  "reputation": 80,
  "intervalMinutes": 60,
  "enabled": true,
  "policy": "review"
}
```

### 成功响应 · 201 · `Source`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `sourceId` | string | 是 | 内容源编号，正整数的十进制字符串 |
| `config` | SourceInput | 是 | 订阅配置 |
| `config.name` | string | 是 | 显示名称，最短长度 1 |
| `config.feedUrl` | string (uri) | 是 | 订阅地址，仅 HTTP(S) |
| `config.protocol` | string | 是 | 订阅格式，可选值 `rss`、`atom` |
| `config.domain` | string | 是 | 技术领域。订阅主机由 feedUrl 解析，不据此推断板块，最短长度 1 |
| `config.defaultBoardId` | string / null | 否 | 每个来源的默认板块。创建时省略为未配置，更新省略则保留，显式 null 清空。未配置时新文章转人工审核 |
| `config.reputation` | integer | 是 | 来源信誉。启用 auto 的来源至少需 80 分，且板块有效、资料及质量合格、查重通过，才可自动常规发布，最小值 0，最大值 100 |
| `config.intervalMinutes` | integer | 是 | 采集间隔（分钟），最小值 1，最大值 2147483647 |
| `config.enabled` | boolean | 是 | 是否启用 |
| `config.policy` | string | 是 | 发布前审核策略，可选值 `review`、`auto` |
| `nextRunAt` | string (date-time) | 是 | 下次运行时间 |

**响应示例**

```json
{
  "sourceId": "8",
  "config": {
    "name": "工程周刊",
    "feedUrl": "https://example.org/feed.xml",
    "protocol": "rss",
    "domain": "数据库",
    "defaultBoardId": "3",
    "reputation": 80,
    "intervalMinutes": 60,
    "enabled": true,
    "policy": "review"
  },
  "nextRunAt": "2026-12-17T11:00:00Z"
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

<a id="op-updatesource"></a>

## 调整采集策略和启停 · `updateSource`

`PUT /api/v1/sources/{sourceId}`　·　需要登录

UC-08。限管理员。停用后下轮跳过，未审候选暂停通过。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `sourceId` | 路径 | string | 是 | 内容源编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `SourceInput`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `name` | string | 是 | 显示名称，最短长度 1 |
| `feedUrl` | string (uri) | 是 | 订阅地址，仅 HTTP(S) |
| `protocol` | string | 是 | 订阅格式，可选值 `rss`、`atom` |
| `domain` | string | 是 | 技术领域。订阅主机由 feedUrl 解析，不据此推断板块，最短长度 1 |
| `defaultBoardId` | string / null | 否 | 每个来源的默认板块。创建时省略为未配置，更新省略则保留，显式 null 清空。未配置时新文章转人工审核 |
| `reputation` | integer | 是 | 来源信誉。启用 auto 的来源至少需 80 分，且板块有效、资料及质量合格、查重通过，才可自动常规发布，最小值 0，最大值 100 |
| `intervalMinutes` | integer | 是 | 采集间隔（分钟），最小值 1，最大值 2147483647 |
| `enabled` | boolean | 是 | 是否启用 |
| `policy` | string | 是 | 发布前审核策略，可选值 `review`、`auto` |

### 请求示例

```http
PUT /api/v1/sources/8 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "name": "工程周刊",
  "feedUrl": "https://example.org/feed.xml",
  "protocol": "rss",
  "domain": "数据库",
  "defaultBoardId": "3",
  "reputation": 80,
  "intervalMinutes": 60,
  "enabled": true,
  "policy": "review"
}
```

### 成功响应 · 200 · `Source`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `sourceId` | string | 是 | 内容源编号，正整数的十进制字符串 |
| `config` | SourceInput | 是 | 订阅配置 |
| `config.name` | string | 是 | 显示名称，最短长度 1 |
| `config.feedUrl` | string (uri) | 是 | 订阅地址，仅 HTTP(S) |
| `config.protocol` | string | 是 | 订阅格式，可选值 `rss`、`atom` |
| `config.domain` | string | 是 | 技术领域。订阅主机由 feedUrl 解析，不据此推断板块，最短长度 1 |
| `config.defaultBoardId` | string / null | 否 | 每个来源的默认板块。创建时省略为未配置，更新省略则保留，显式 null 清空。未配置时新文章转人工审核 |
| `config.reputation` | integer | 是 | 来源信誉。启用 auto 的来源至少需 80 分，且板块有效、资料及质量合格、查重通过，才可自动常规发布，最小值 0，最大值 100 |
| `config.intervalMinutes` | integer | 是 | 采集间隔（分钟），最小值 1，最大值 2147483647 |
| `config.enabled` | boolean | 是 | 是否启用 |
| `config.policy` | string | 是 | 发布前审核策略，可选值 `review`、`auto` |
| `nextRunAt` | string (date-time) | 是 | 下次运行时间 |

**响应示例**

```json
{
  "sourceId": "8",
  "config": {
    "name": "工程周刊",
    "feedUrl": "https://example.org/feed.xml",
    "protocol": "rss",
    "domain": "数据库",
    "defaultBoardId": "3",
    "reputation": 80,
    "intervalMinutes": 60,
    "enabled": true,
    "policy": "review"
  },
  "nextRunAt": "2026-12-17T11:00:00Z"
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

<a id="op-harvest"></a>

## 手动采集 · `harvest`

`POST /api/v1/sources/{sourceId}/runs`　·　需要登录

UC-09、23。限管理员，启用源可排队，单源超时最多自动重试 3 次。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `sourceId` | 路径 | string | 是 | 内容源编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

无请求体。

### 请求示例

```http
POST /api/v1/sources/8/runs HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
```

### 成功响应 · 202 · `RunResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `runId` | string | 是 | 采集任务编号，正整数的十进制字符串 |
| `status` | string | 是 | 当前处理状态，可选值 `queued`、`running`、`completed`、`failed` |

**响应示例**

```json
{
  "runId": "21",
  "status": "queued"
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

<a id="op-runs"></a>

## 逐源采集任务 · `runs`

`GET /api/v1/harvest-runs`　·　需要登录

UC-09、21、23。限管理员，统计按批内首次结果计算。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `sourceId` | 查询 | string | 否 | 内容源编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |
| `from` | 查询 | string (date-time) | 否 | 起始时间 |
| `to` | 查询 | string (date-time) | 否 | 结束时间 |

无请求体。

### 请求示例

```http
GET /api/v1/harvest-runs?sourceId=8&limit=20&from=2026-12-17T09%3A15%3A00Z&to=2026-12-17T11%3A00%3A00Z HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `RunsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].run` | RunResult | 是 | 采集任务 |
| `items[].run.runId` | string | 是 | 采集任务编号，正整数的十进制字符串 |
| `items[].run.status` | string | 是 | 当前处理状态，可选值 `queued`、`running`、`completed`、`failed` |
| `items[].sourceId` | string | 是 | 内容源编号，正整数的十进制字符串 |
| `items[].batchKey` | string | 是 | 来源内的批次标识，最短长度 1 |
| `items[].retries` | integer | 是 | 已重试次数，最小值 0 |
| `items[].added` | integer | 是 | 新增条目数，最小值 0 |
| `items[].duplicates` | integer | 是 | 已有关联条目数，最小值 0 |
| `items[].pending` | integer | 是 | 待审核数，最小值 0 |
| `items[].failed` | integer | 是 | 失败数，最小值 0 |
| `items[].failure` | string | 否 | 失败原因，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "run": {
        "runId": "21",
        "status": "completed"
      },
      "sourceId": "8",
      "batchKey": "feed-8-20261217",
      "retries": 0,
      "added": 1,
      "duplicates": 0,
      "pending": 0,
      "failed": 0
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

<a id="op-runitems"></a>

## 追查条目回执 · `runItems`

`GET /api/v1/harvest-runs/{runId}/items`　·　需要登录

UC-09、21、23。限管理员。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `runId` | 路径 | string | 是 | 采集任务编号，正整数的十进制字符串 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/harvest-runs/21/items?limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `RunItemsPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].inputKey` | string | 是 | 批次内输入标识，最短长度 1 |
| `items[].candidateId` | string | 否 | 管理员追溯所用的关联候选编号，审核结束后仍提供。无候选时省略，正整数的十进制字符串 |
| `items[].initialOutcome` | string | 是 | 首次处理结果，用于批次统计，可选值 `published`、`linked`、`pending`、`failed` |
| `items[].receipt` | Receipt | 是 | 当前回执 |
| `items[].receipt.receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| `items[].receipt.outcome` | string | 是 | 本次处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| `items[].receipt.postId` | string | 否 | 原帖当前可读时才返回，正整数的十进制字符串 |
| `items[].receipt.candidateId` | string | 否 | 候选编号，正整数的十进制字符串 |
| `items[].receipt.reason` | string | 否 | 退回或失败时说明原因，最短长度 1 |
| `items[].receipt.mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "inputKey": "article-7",
      "initialOutcome": "published",
      "receipt": {
        "receiptId": "302",
        "outcome": "published",
        "postId": "68"
      }
    }
  ]
}
```

### 错误响应

| HTTP | 原因 | JSON 示例 |
| --- | --- | --- |
| 401 | 会话无效或已退出 | `{"code": "SESSION_EXPIRED", "message": "会话无效或已退出。"}` |
| 403 | 权限、来源或防伪校验失败 | `{"code": "FORBIDDEN", "message": "权限、来源或防伪校验失败。"}` |
| 404 | 资源不存在或不可见 | `{"code": "NOT_FOUND", "message": "资源不存在或不可见。"}` |
| 422 | 请求字段不满足约束 | `{"code": "INVALID_INPUT", "message": "请求字段不满足约束。"}` |

<a id="op-seeds"></a>

## 批量导入种子 · `seeds`

`POST /api/v1/seed-imports`　·　需要登录

UC-10。限管理员，每行按批次和行号去重并保留遴选理由。行标识和规范化后的原文地址各最多 2600 个 UTF-8 字节。逐行复验权限并提交，中断后可用原请求键重试整批。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `SeedBatch`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `reason` | string | 是 | 须填写具体理由，最短长度 1 |
| `items` | object[] | 是 | 条目列表，最少元素 1 |
| `items[].rowKey` | string | 是 | 批次内唯一行标识，最多 2600 个 UTF-8 字节，最短长度 1 |
| `items[].originalUrl` | string (uri) | 是 | 绝对 HTTP(S) 原文地址，去掉锚点和 utm_* 参数后最多 2600 个 UTF-8 字节，仅 HTTP(S) |
| `items[].title` | string | 是 | 标题，最短长度 1 |
| `items[].source` | string | 是 | 来源名称，最短长度 1 |
| `items[].boardId` | string | 是 | 板块编号，正整数的十进制字符串 |

### 请求示例

```http
POST /api/v1/seed-imports HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "reason": "包含执行计划与索引调整前后的对比。",
  "items": [
    {
      "rowKey": "row-1",
      "originalUrl": "https://example.org/article/7?utm_source=weekly",
      "title": "PostgreSQL 慢查询排查实践",
      "source": "工程周刊",
      "boardId": "3"
    }
  ]
}
```

### 成功响应 · 200 · `BatchResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `receipts` | Receipt[] | 是 | 逐行处理回执 |
| `receipts[].receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| `receipts[].outcome` | string | 是 | 本次处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| `receipts[].postId` | string | 否 | 原帖当前可读时才返回，正整数的十进制字符串 |
| `receipts[].candidateId` | string | 否 | 候选编号，正整数的十进制字符串 |
| `receipts[].reason` | string | 否 | 退回或失败时说明原因，最短长度 1 |
| `receipts[].mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |

**响应示例**

```json
{
  "receipts": [
    {
      "receiptId": "302",
      "outcome": "published",
      "postId": "68"
    }
  ]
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
| 503 | 查重服务或数据库暂不可用 | `{"code": "DEDUP_UNAVAILABLE", "message": "外链查重暂不可用，请稍后重试。"}` |

<a id="op-candidates"></a>

## 候选队列及匹配依据 · `candidates`

`GET /api/v1/candidates`　·　需要登录

UC-10。管理员只查看送审快照和相关原文。关键词在标题、摘要中按不区分大小写的字面子串匹配，百分号和下划线按普通字符处理。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `sourceId` | 查询 | string | 否 | 内容源编号，正整数的十进制字符串 |
| `status` | 查询 | string | 否 | 当前处理状态，可选值 `pending`、`published`、`linked`、`returned`、`merged` |
| `q` | 查询 | string | 否 | 搜索关键词，最短长度 1 |
| `cursor` | 查询 | string | 否 | 上一页返回的游标，最短长度 1 |
| `limit` | 查询 | integer | 否 | 每页条数，最小值 1，最大值 100，默认值 20 |

无请求体。

### 请求示例

```http
GET /api/v1/candidates?sourceId=8&status=pending&q=PostgreSQL&limit=20 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
```

### 成功响应 · 200 · `CandidatesPage`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | Candidate[] | 是 | 条目列表 |
| `items[].candidateId` | string | 是 | 候选编号，正整数的十进制字符串 |
| `items[].version` | integer | 是 | 候选版本，补全和批量审核时原样回传，最小值 1 |
| `items[].source` | string | 否 | 管理员核实的来源名称，不改变来源编号，最短长度 1 |
| `items[].status` | string | 是 | 当前处理状态，可选值 `pending`、`published`、`linked`、`returned`、`merged` |
| `items[].title` | string | 否 | 标题，最短长度 1 |
| `items[].summary` | string | 否 | 摘要 |
| `items[].originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `items[].sourceId` | string | 否 | 内容源编号，正整数的十进制字符串 |
| `items[].boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `items[].reason` | string | 是 | 操作或处理原因，最短长度 1 |
| `items[].submittedReason` | string | 否 | 提交时的推荐理由，最短长度 1 |
| `items[].matches` | object[] | 是 | 相似原文列表 |
| `items[].matches[].resourceId` | string | 是 | 原文编号，正整数的十进制字符串 |
| `items[].matches[].title` | string | 是 | 标题，最短长度 1 |
| `items[].matches[].similarity` | number | 是 | 相似度，最小值 0，最大值 1 |
| `items[].mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |
| `items[].receiptIds` | string[] | 否 | 关联的回执编号 |
| `items[].inputs` | HarvestInput / MemberInput / SeedInput[] | 否 | 仅限管理员。按回执编号升序列出全部关联输入，保留同一来源的多次采集。成员请求键与私稿不返回 |
| HarvestInput · `items[].inputs[].kind` | string | 是 | 固定值 `harvest` |
| HarvestInput · `items[].inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `items[].inputs[].runId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `items[].inputs[].sourceId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `items[].inputs[].sourceName` | string | 是 | 当前配置中的来源名，以 sourceId 为准 |
| MemberInput · `items[].inputs[].kind` | string | 是 | 固定值 `member` |
| MemberInput · `items[].inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| MemberInput · `items[].inputs[].memberId` | string | 是 | 正整数的十进制字符串 |
| SeedInput · `items[].inputs[].kind` | string | 是 | 固定值 `seed` |
| SeedInput · `items[].inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| SeedInput · `items[].inputs[].seedId` | string | 是 | 正整数的十进制字符串 |
| `items[].attribution` | string | 否 | 署名或引用说明，最短长度 1 |
| `nextCursor` | string | 否 | 下一页游标，沿用原筛选条件，最短长度 1 |

**响应示例**

```json
{
  "items": [
    {
      "candidateId": "91",
      "version": 1,
      "status": "pending",
      "title": "PostgreSQL 慢查询排查实践",
      "originalUrl": "https://example.org/article/7?utm_source=weekly",
      "boardId": "3",
      "reason": "与已有文章标题相近。",
      "matches": [
        {
          "resourceId": "67",
          "title": "PostgreSQL 慢查询排查",
          "similarity": 0.82
        }
      ],
      "receiptIds": [
        "301"
      ]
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

<a id="op-completecandidate"></a>

## 补充候选元数据 · `completeCandidate`

`PUT /api/v1/candidates/{candidateId}`　·　需要登录

UC-10。限管理员。传入读取时的 version，旧版本返回 409。省略的元数据沿用原值。命中已有原文则关联，命中待审项则返回原候选及 mergedInto，其他情况刷新匹配后留待审核。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `candidateId` | 路径 | string | 是 | 候选编号，正整数的十进制字符串 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `CandidateEdit`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `version` | integer | 是 | 候选版本，补全和批量审核时原样回传，最小值 1 |
| `title` | string | 是 | 标题，最短长度 1 |
| `summary` | string | 否 | 摘要 |
| `originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `boardId` | string | 是 | 板块编号，正整数的十进制字符串 |
| `source` | string | 否 | 来源名称，最短长度 1 |
| `attribution` | string | 否 | 署名或引用说明，最短长度 1 |

### 请求示例

```http
PUT /api/v1/candidates/91 HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "version": 1,
  "title": "PostgreSQL 慢查询排查实践",
  "originalUrl": "https://example.org/article/7?utm_source=weekly",
  "boardId": "3",
  "source": "工程周刊"
}
```

### 成功响应 · 200 · `Candidate`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `candidateId` | string | 是 | 候选编号，正整数的十进制字符串 |
| `version` | integer | 是 | 候选版本，补全和批量审核时原样回传，最小值 1 |
| `source` | string | 否 | 管理员核实的来源名称，不改变来源编号，最短长度 1 |
| `status` | string | 是 | 当前处理状态，可选值 `pending`、`published`、`linked`、`returned`、`merged` |
| `title` | string | 否 | 标题，最短长度 1 |
| `summary` | string | 否 | 摘要 |
| `originalUrl` | string (uri) | 否 | 原始文章链接，仅 HTTP(S) |
| `sourceId` | string | 否 | 内容源编号，正整数的十进制字符串 |
| `boardId` | string | 否 | 板块编号，正整数的十进制字符串 |
| `reason` | string | 是 | 操作或处理原因，最短长度 1 |
| `submittedReason` | string | 否 | 提交时的推荐理由，最短长度 1 |
| `matches` | object[] | 是 | 相似原文列表 |
| `matches[].resourceId` | string | 是 | 原文编号，正整数的十进制字符串 |
| `matches[].title` | string | 是 | 标题，最短长度 1 |
| `matches[].similarity` | number | 是 | 相似度，最小值 0，最大值 1 |
| `mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |
| `receiptIds` | string[] | 否 | 关联的回执编号 |
| `inputs` | HarvestInput / MemberInput / SeedInput[] | 否 | 仅限管理员。按回执编号升序列出全部关联输入，保留同一来源的多次采集。成员请求键与私稿不返回 |
| HarvestInput · `inputs[].kind` | string | 是 | 固定值 `harvest` |
| HarvestInput · `inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `inputs[].runId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `inputs[].sourceId` | string | 是 | 正整数的十进制字符串 |
| HarvestInput · `inputs[].sourceName` | string | 是 | 当前配置中的来源名，以 sourceId 为准 |
| MemberInput · `inputs[].kind` | string | 是 | 固定值 `member` |
| MemberInput · `inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| MemberInput · `inputs[].memberId` | string | 是 | 正整数的十进制字符串 |
| SeedInput · `inputs[].kind` | string | 是 | 固定值 `seed` |
| SeedInput · `inputs[].receiptId` | string | 是 | 正整数的十进制字符串 |
| SeedInput · `inputs[].seedId` | string | 是 | 正整数的十进制字符串 |
| `attribution` | string | 否 | 署名或引用说明，最短长度 1 |

**响应示例**

```json
{
  "candidateId": "91",
  "version": 1,
  "status": "pending",
  "title": "PostgreSQL 慢查询排查实践",
  "originalUrl": "https://example.org/article/7?utm_source=weekly",
  "boardId": "3",
  "reason": "与已有文章标题相近。",
  "matches": [
    {
      "resourceId": "67",
      "title": "PostgreSQL 慢查询排查",
      "similarity": 0.82
    }
  ],
  "receiptIds": [
    "301"
  ],
  "inputs": [
    {
      "kind": "harvest",
      "receiptId": "301",
      "runId": "101",
      "sourceId": "8",
      "sourceName": "工程周刊"
    }
  ]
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
| 503 | 查重服务或数据库暂不可用 | `{"code": "DEDUP_UNAVAILABLE", "message": "外链查重暂不可用，请稍后重试。"}` |

<a id="op-batchdecide"></a>

## 批量复核 · `batchDecide`

`POST /api/v1/candidate-decisions`　·　需要登录

UC-10。限管理员。每项须携带读取时的 version。按输入顺序逐项独立提交，版本冲突和资料不全等业务错误按项返回。原键重放复用结果，修改失败项后仅用新键提交需重试的条目。

### 请求参数

| 参数 | 位置 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- | --- |
| `df_session` | Cookie | string | 是 | 登录时签发的会话令牌 |
| `X-CSRF-Token` | 请求头 | string | 是 | 通过 GET /session 取得，登录后轮换，最短长度 1 |
| `Idempotency-Key` | 请求头 | string | 是 | 同一业务动作重试必须复用，最短长度 1，最长长度 128 |

**JSON 请求体 · `BatchDecisions`**　必填

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表，最少元素 1 |
| `items[].candidateId` | string | 是 | 候选编号，正整数的十进制字符串 |
| `items[].version` | integer | 是 | 候选版本，补全和批量审核时原样回传，最小值 1 |
| `items[].decision` | IntakeDecision | 是 | 单项复核决定 |
| 方案 1 · `items[].decision.action` | string | 是 | 执行的动作，可选值 `approve`、`return` |
| 方案 1 · `items[].decision.reason` | string | 是 | 须填写具体理由，最短长度 1 |
| 方案 2 · `items[].decision.action` | string | 是 | 执行的动作，可选值 `link` |
| 方案 2 · `items[].decision.resourceId` | string | 是 | 原文编号，正整数的十进制字符串 |
| 方案 2 · `items[].decision.reason` | string | 是 | 须填写具体理由，最短长度 1 |

### 请求示例

```http
POST /api/v1/candidate-decisions HTTP/1.1
Host: community.example.org
Cookie: df_session=demo-session
X-CSRF-Token: demo-csrf-value
Idempotency-Key: demo-request-67
Content-Type: application/json

{
  "items": [
    {
      "candidateId": "91",
      "version": 1,
      "decision": {
        "action": "link",
        "resourceId": "67",
        "reason": "核实为同篇镜像。"
      }
    },
    {
      "candidateId": "92",
      "version": 1,
      "decision": {
        "action": "return",
        "reason": "缺少可核验的署名。"
      }
    }
  ]
}
```

### 成功响应 · 200 · `BatchDecisionResult`

| 字段 | 类型 | 必填 | 说明与约束 |
| --- | --- | --- | --- |
| `items` | object[] | 是 | 条目列表 |
| `items[].candidateId` | string | 是 | 候选编号，正整数的十进制字符串 |
| `items[].result` | Receipt / Error | 是 | 单项回执或错误 |
| Receipt · `items[].result.receiptId` | string | 是 | 输入回执编号，正整数的十进制字符串 |
| Receipt · `items[].result.outcome` | string | 是 | 本次处理结果，可选值 `published`、`linked`、`pending`、`returned`、`failed` |
| Receipt · `items[].result.postId` | string | 否 | 原帖当前可读时才返回，正整数的十进制字符串 |
| Receipt · `items[].result.candidateId` | string | 否 | 候选编号，正整数的十进制字符串 |
| Receipt · `items[].result.reason` | string | 否 | 退回或失败时说明原因，最短长度 1 |
| Receipt · `items[].result.mergedInto` | string | 否 | 合并后保留的候选编号，正整数的十进制字符串 |
| Error · `items[].result.code` | string | 是 | 业务错误码，示例值仅用于说明，最短长度 1 |
| Error · `items[].result.message` | string | 是 | 可向用户展示的说明，最短长度 1 |
| Error · `items[].result.retryAt` | string (date-time) | 否 | 最早可重试时间 |

**响应示例**

```json
{
  "items": [
    {
      "candidateId": "91",
      "result": {
        "receiptId": "301",
        "outcome": "linked",
        "postId": "67"
      }
    },
    {
      "candidateId": "92",
      "result": {
        "code": "STATE_CONFLICT",
        "message": "候选已由另一位管理员裁定。"
      }
    }
  ]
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
| 503 | 查重服务或数据库暂不可用 | `{"code": "DEDUP_UNAVAILABLE", "message": "外链查重暂不可用，请稍后重试。"}` |
