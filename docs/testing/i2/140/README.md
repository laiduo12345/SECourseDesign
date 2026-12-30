# I2-K05　候选补全与批量审核验证

[#140](https://github.com/laiduo12345/SECourseDesign/issues/140) · [FR-10](../../../srs.md) · [AT-07](../../cases.md#at-07) · [FT-04](../../cases.md#ft-04) · [审核设计](../../../detail/intake.md) · [HTTP 契约](../../../../api/reference/03-intake.md#op-completecandidate)

## 复测

使用 PostgreSQL 18 的隔离测试库，按[数据库说明](../../../../db/README.md)设置 `TEST_DATABASE_URL`。正式部署前先执行 `0004_i2_candidate_review` 迁移。测试在各自临时 schema 下建表，结束后自动清理。采集测试直接接收固化的订阅快照，使用真实规范化策略、PostgreSQL 锁和 HTTP 会话。无需网络订阅或另一位开发者的服务。

```sh
python -m pytest -q backend/tests/intake/test_batch_review.py backend/tests/test_i2_contract.py
python -m pytest -q backend/tests/intake backend/tests/reading backend/tests/db
python docs/design/check_design.py
```

[测试代码](../../../../backend/tests/intake/test_batch_review.py)中的 `test_mixed_batch_and_replay` 逐项比对 [intake.json](../../../../api/examples/i2/intake.json) 的 `mixed` 请求和响应。此用例单独初始化数据，编号与 K01 演示库无关。管理员发送 `POST /api/v1/candidate-decisions`，携带当前会话、来源、CSRF 令牌和 `Idempotency-Key: batch`。每项读取的版本均为 1。

| 顺序 | 候选与动作 | 逐项结果 |
| --- | --- | --- |
| 1 | 1，确认与原文 1 重复 | 回执 2 关联帖子 1 |
| 2 | 3，尝试通过缺链项 | `INVALID_INPUT`，保持待审 |
| 3 | 2，确认异址同题文章独立 | 回执 3 发布帖子 2 |
| 4 | 4，退回 | 回执 5 保留“缺少署名” |
| 5 | 2，以旧版本再次裁定 | `STATE_CONFLICT` |
| 6 | 999，不存在 | `NOT_FOUND` |

| 核对时机 | 公开帖 | 有效裁定 | 候选审计 | 首次待审回执 |
| --- | ---: | ---: | ---: | ---: |
| 提交前 | 1 | 0 | 0 | 4 |
| 六项完成后 | 2 | 3 | 3 | 4 |
| 原键重放后 | 2 | 3 | 3 | 4 |

重排原请求复用原键会得到 409。重新投递别名仍指向帖子 1，公开数保持 2。最后加入一个无重叠标题的可信源对照，常规公开数增至 3。

## 其他验证路径

- **补全与合并**　缺链不能发布，补齐后重新规范化并比较标题、摘要。补链命中原帖时沿用既有地址角色。命中待审项时，原候选保留去向，目标版本递增。即使转入回执编号更小，原发起人、板块与送审稿归属也保持正确。退回后草稿回私有。
- **来源及权限**　停用来源或更换订阅地址后，旧候选通过请求得到冲突，仍可退回。普通成员不能补全或批审。已隐藏的帖子在回执重放时省略 `postId`。撤销权限后原键也不可读取。
- **两管理员竞争**　`test_concurrent_reviewers_have_one_winner` 让两位管理员以相同版本分别提交通过和退回。测试锁住候选表并等待两个 PostgreSQL 请求都排队后释放。只接受一个成功和一个冲突，数据库只新增一份决定和一条裁定审计。
- **逐项回滚**　第二项在写审核日志时触发临时数据库约束，已创建的原文、版本和帖子随该项回滚，前后两项退回均成功。另测第二项执行前撤销角色，恢复权限后重放可复用首项并补齐第二项。
- **联调边界**　此处验证每份回执的 `initial_outcome`、当前 `outcome` 和 `runIds` 审计。批次读取接口由 [#135](https://github.com/laiduo12345/SECourseDesign/issues/135) 负责，页面由 [#153](https://github.com/laiduo12345/SECourseDesign/issues/153) 负责。新请求从候选列表原样回传必填正整数 `version`，原单审请求格式保持兼容。
