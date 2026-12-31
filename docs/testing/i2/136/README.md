# I2-L06 采集中断恢复前后的数据核对工具

[#136](https://github.com/laiduo12345/SECourseDesign/issues/136) · Story #16 · NFR-04 · UC-23 · IT-02 / DEP-T3

实现：[backend/tools/recovery_check.py](../../../../backend/tools/recovery_check.py)，测试：[test_recovery_check.py](../../../../backend/tests/tools/test_recovery_check.py)。工具只读三个 JSON 文件，不连接数据库、不写输入/输出文件；同一批文件重复运行字节不变。

## 使用

```powershell
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
$fixtures = "backend/samples/fixtures/i2/recovery"
& $python -m backend.tools.recovery_check `
  --manifest "$fixtures/manifest.json" `
  --before "$fixtures/before.json" `
  --after "$fixtures/after.json"
```

退出码：`0` 通过；`1` 发现恢复异常；`2` 参数/JSON 不可读。加 `--json` 输出机器可读完整报告。

输入：

- `manifest`：`{runId, batchKey, items:[{inputKey, snapshot}]}`；原始清单的每个输入必须出现在恢复后。
- `before` / `after`：`{run:{runId, batchKey, status, retries, initialCounts?}, items:[...]}`。条目支持 L05 风格 `inputKey/initialOutcome/outcome/receipt({receiptId,outcome,postId,candidateId})/resourceId/postId/candidateId/snapshot`，也兼容 K06 演练的 `key/initial/current/receipt(数字)/resource/post/candidate/snapshot`。

报告包含 `added`（补齐回执的输入）、`missing`、`unexpected`、`duplicates`、`batchChanged/batchChanges`、`changedReferences`、`initialOutcomeChanges`、`currentOutcomeChanges`、`firstCounts`（before/after/delta/expectedDelta）、`sharedResources`、`duplicatePublications`、`violations`。同一原文多份输入共享一个 `resourceId` 和 `postId` 属合法，列入 `sharedResources`；同一原文多帖、同一帖多原文或同一输入多帖才进入 `duplicatePublications` 和失败报告。人工审核只改 `current` 时列入 `currentOutcomeChanges` 而不报错；改写 `initialOutcome` 会报 `initialOutcome_changed` 和/或 `first_statistics_changed`。

## 恢复与审核的区分

同一批次内每份输入必须拥有独立回执。检查器分别核对恢复前后的回执归属，发现重号时返回 `duplicate_receipt` 并给出回执号和全部受影响的输入键。只要任一文件给出批次号或批次键，前后快照就都需提供相同的对应字段。别名、顶层字段和回执内的同名引用必须一致，首次结果必须是 published、linked、pending、failed 之一。

审核通过或关联已有原文时，原待审回执可以补上原来没有的原文和帖子引用。审核退回可以只改变当前结果。三种裁定都必须保留回执号、原候选编号、首次结果和已有引用，且仍要通过重复发布检查。候选合并的去向由 `mergedInto` 表达。

## 固定样例

`backend/samples/fixtures/i2/recovery/`：

| 文件 | 预期 |
| --- | --- |
| `manifest.json` / `before.json` / `after.json` | 通过：补齐 `alias`、`missing`，首次计数 delta=`linked+1,pending+1`；原文 1 的 `fresh/alias/known` 三份输入共享公开帖 1 |
| `after_review.json` | 通过：`reviewed` 仅 `pending -> returned` 的当前结果变化，不误报，首次计数仍一致 |
| `bad_missing.json` | 退出 1：`missing_input` 定位 `missing` |
| `bad_duplicate_post.json` | 退出 1：`duplicate_publication`（resource 1 出现帖子 1 和 2）和 `postIds_changed` 定位 `known` |
| `bad_batch.json` | 退出 1：`batch_changed`，runId `7 -> 8` |
| `bad_first_changed.json` | 退出 1：`initialOutcome_changed`（`fresh`）与 `first_statistics_changed` |

## 真实演练复跑

从 [K06 真实停机演练记录](../141/recovery.txt)（受测提交 `680b6e8`）提取的脱敏清单、恢复前后快照保存在本目录：[real-manifest.json](real-manifest.json)、[real-before.json](real-before.json)、[real-after.json](real-after.json)，复跑通过报告见 [real-report.json](real-report.json)。命令：

```powershell
& $python -m backend.tools.recovery_check `
  --manifest docs/testing/i2/136/real-manifest.json `
  --before docs/testing/i2/136/real-before.json `
  --after docs/testing/i2/136/real-after.json --json
```

真实演练结果：runId `2`、同一 batchKey，3 个输入均保留快照；补齐 2 个回执，首次计数由 `published=1` 增至 `published=2,pending=1`，与预期新增一致，`ok=true`、无 violations。固定样例和 K06 真实演练快照分别来源，均不是新造的业务库写入。

## 本地结果

```powershell
& $python -m pytest -q backend/tests/tools/test_recovery_check.py
```

2026-12-31 本地复跑 24 项全部通过，覆盖正常恢复、三种人工裁定、缺项、重复回执与发帖、批次改变或缺失、引用冲突、首次结果和汇总，以及命令行退出码和输入文件只读检查。K06 固定演练记录的输出与随附报告一致。
