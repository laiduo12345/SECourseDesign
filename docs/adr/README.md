# DevForum 架构决策记录

[系统架构与模块职责](../design/architecture.md) · [需求追溯矩阵](../requirements-traceability-v1.md)

六项决策随 [#42](https://github.com/laiduo12345/SECourseDesign/pull/42) 提交，检索与权限的修订见[评审记录](../design/review.md)。每份记录说明选了什么、为什么这样选，以及为此放弃了什么。业务判据如有调整，应同步更新[需求变更记录](../requirements-changes.md)。

| 编号 | 主题 | 主要选择 |
| --- | --- | --- |
| [ADR-01](ADR-01-frontend.md) | 浏览器端 | 用 Vue 3 单页应用承载社区和审核后台。 |
| [ADR-02](ADR-02-backend-architecture.md) | 应用边界与后端 | 用 FastAPI 模块化单体管理跨模块事务。 |
| [ADR-03](ADR-03-database.md) | 持久化与并发 | 用 PostgreSQL 约束守住并发写入的一致性。 |
| [ADR-04](ADR-04-search-authorization.md) | 检索与权限 | 在 PostgreSQL 中先检查可见性，再筛选和分页。 |
| [ADR-05](ADR-05-collection-notification.md) | 采集、故障与通知 | 独立 Worker 执行采集，核心通知与业务同事务提交。 |
| [ADR-06](ADR-06-api-session-deployment.md) | 契约、会话与部署 | 以 OpenAPI 约定接口，采用可撤销会话和单机 Compose。 |
