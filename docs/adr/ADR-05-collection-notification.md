# ADR-05　采集、故障与通知

[评审记录](../design/review.md)　·　[决策目录](README.md)　·　[系统架构](../design/architecture.md)

## 选了什么

独立 Worker 从 PostgreSQL 领取有期限的任务租约，按来源和批次去重。先提交租约，再在事务外用 HTTPX 拉取订阅，用 feedparser 解析 RSS 和 Atom。条目逐条提交，按 [SQ-02](../../models/sequence-collection-recovery.mmd) 隔离故障、限制重试并恢复缺项。

## 为什么

外部请求超时不应占用发帖事务。若写完条目后进程中断，下一次执行可以按批次清单只补缺项。回复、采纳和举报结案的核心通知则随业务短事务一起提交，按事件与接收成员去重，用户刷新收件箱即可看到结果。

## 放弃了什么

放弃在每个 API 进程中分别调度任务，避免多进程重复执行。首版不引入 Redis、Celery 或独立消息队列，减少部署与投递协调成本，但核心通知会占用业务事务时间。若关注更新或批量公告拖慢写入，再考虑在事务中保存待投递记录，由独立消费者送达。

---

相关需求　[NFR-04](../requirements-traceability-v1.md#nfr-04) · [NFR-06](../requirements-traceability-v1.md#nfr-06) · [NFR-08](../requirements-traceability-v1.md#nfr-08)
