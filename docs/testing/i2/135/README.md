# I2-L05 采集批次与逐条回执查询

[#135](https://github.com/laiduo12345/SECourseDesign/issues/135) · Story #14/#16 · FR-09 / FR-21 · UC-09 · IT-02

实现：[harvest/routes.py](../../../../backend/app/harvest/routes.py)、[harvest/catalog.py](../../../../backend/app/harvest/catalog.py)、[harvest/models.py](../../../../backend/app/harvest/models.py)。测试：[test_harvest_history.py](../../../../backend/tests/intake/test_harvest_history.py)。

## 只读接口

- `GET /api/v1/harvest-runs`：仅管理员；按 `sourceId`、`cursor`、`limit`、`from`、`to` 筛选/分页。返回 `run` 当前状态、`sourceId`、`batchKey`、`retries`、`failure`，以及按批内 `intake_records.initial_outcome` 统计的 `added`（published）、`duplicates`（linked）、`pending`、`failed`。`from/to` 必须带时区。
- `GET /api/v1/harvest-runs/{runId}/items`：仅管理员；未知批次 404，空批次返回 `{"items":[]}`；按 `inputKey` 升序游标分页，不串批。每个条目返回 `candidateId`、`initialOutcome` 和当前 `receipt`（不再用首次结果冒充当前回执）。条目按已提交的 `harvest_items` + `intake_records` 追溯，审核后 `initialOutcome` 不变、当前 `receipt.outcome/postId` 随裁定更新。
- 读取不触发重跑，不返回快照正文、口令或令牌；普通成员 403、游客 401。

## 固定数据与审核前后

测试在隔离库固定构造：来源 1 自动策略的批次 1（published / linked / pending 各 1）、来源 2 人工审核策略的批次 2（1 个 pending 候选）、来源 3 的失败批次 3（无条目、重试 3 次、中文脱敏失败原因）。管理员对批次 2 的候选 2 执行 `approve` 后第二次查询：

- 批次 2 的 `added/duplicates/pending` 仍为 `0/0/1`，首次统计未改；
- 条目 `review-item` 的 `initialOutcome` 仍为 `pending`，当前回执由 `pending/candidateId=2` 变为 `published/postId=2`，顶层 `candidateId` 仍为 `2`；
- 对应审核决定回执号为 `4`，批次号为 `2`，批次 1 的三条回执号为 `1/2/3`，彼此不串批。

```powershell
& $python -m pytest -q backend/tests/intake/test_harvest_history.py
```

2026-12-31 本地实跑 **3 passed**。
