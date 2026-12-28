# ADR-06　契约、会话与部署

[评审记录](../design/review.md)　·　[决策目录](README.md)　·　[系统架构](../design/architecture.md)

## 选了什么

HTTP 接口采用 REST 和 JSON，以 OpenAPI 3.1 契约为准。先评审契约，编码阶段据此生成前端类型，并在 CI 中与后端导出的接口定义比对。开发和集成测试使用同一套单机 Docker Compose 服务配置。

使用随机会话令牌，服务端只保存令牌摘要，退出时撤销会话。Cookie 设置 HttpOnly、Secure 和 SameSite，写请求校验来源和防伪令牌，日志排除口令和令牌。

## 为什么

契约让前后端可以在实现前核对请求、响应及错误模型。服务端会话使退出后的旧令牌立即失效。共用 Compose 配置便于在开发和集成测试环境重现采集中断与任务恢复。

## 放弃了什么

放弃完全无状态的访问令牌，承担服务端会话存储和查询成本，避免额外构建令牌撤销机制。单机 Compose 无法在主机故障时自动切换，数据库持久卷和备份需独立管理。若后续明确要求多节点可用性，再评估编排平台。

---

相关需求　[NFR-02](../requirements-traceability-v1.md#nfr-02) · [NFR-03](../requirements-traceability-v1.md#nfr-03) · [NFR-04](../requirements-traceability-v1.md#nfr-04)
