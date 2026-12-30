# I2-K06 采集租约、故障隔离与原批次恢复

[#141](https://github.com/laiduo12345/SECourseDesign/issues/141) · [NFR-04](../../../srs.md) · [IT-02](../../cases.md#it-02) · [DEP-T3](../../../detail/deployment.md) · [管理员重跑接口](../../../../api/reference/03-intake.md#op-retryharvest)

## 值守操作

1. 按 [K02 启停说明](../137/README.md)配置并启动 Worker。用 `docker compose --profile harvest logs --tail 100 worker` 查看来源编号、批次号、租约、重试次数、脱敏错误及按 `initial_outcome` 分组的首次计数。条目写入时会续租，最新截止时间以数据库的 `lease_until` 为准。
2. 若进程中断，恢复 Worker 后等待原租约过期。实例会自动重领。若来源超时耗尽重试，先修复来源，再由管理员向 `POST /api/v1/harvest-runs/{runId}/retry` 发送原批次号、会话、当前 CSRF 令牌和新的幂等键，无请求体。成功返回 202、原 `runId` 和状态。不要用新采集操作替代重跑。
3. 核对批次号、清单、原回执和补齐的回执。请求结果不确定时复用原键，服务端复查权限并返回原任务现态。后续人工裁定会更新 `outcome`，首次计数不变。

| 场景 | 执行规则 |
| --- | --- |
| 来源连续超时 | 每次领取只拉取一次。订阅读取超时后按原批次重新排队，最多再试三次。每次后移一个实际批次位置，使正常来源有机会先执行，也避免持续新任务让旧任务无限等待。格式错误、出口拒绝与条目处理异常不触发拉取重试。 |
| 实例竞争 | 按来源串行领取，跳过其他实例锁住的行，提交五分钟租约后才发起网络请求。固化清单与逐项接收分别在事务内锁批次，以数据库签发的精确到期时间核对持有者，在提交前复核有效期并续租。确认批次时先锁行，再读取数据库时间，过期写入失效。 |
| 清单已保存 | 按 `(run_id, input_key)` 找出无回执的快照，复核原订阅指纹后逐项提交。全部条目均已提交时直接确认。没有清单才重新获取订阅，空订阅直接完成。 |
| 管理员恢复 | 允许重跑失败或租约已过期的运行中任务。停用来源、排队中、有效租约或已完成的任务使用新键均返回 409。手动重跑保留原批次、清单、回执和上轮次数审计，开启新一轮重试。自动重领保留本轮次数。普通成员返回 403。 |

## 复现中断与清理

从仓库根目录执行。后端测试使用 Python 3.13、[开发依赖](../../../../backend/requirements-dev.txt) 与指向专用 PostgreSQL 18 测试库的 `TEST_DATABASE_URL`，库名须以 `_test` 结尾。容器演练使用 Docker Compose 2.24.4+ 与安装了 `cryptography>=42` 的 Python，独立创建数据库。

```sh
python -m pytest -q backend/tests/intake/test_harvest_recovery.py backend/tests/intake/test_harvest.py
python -m deploy.check_compose
python -u docs/testing/i2/141/recovery.py
```

[隔离演练脚本](recovery.py)创建随机项目、临时证书、独立网络、卷和本机随机 HTTPS 端口。[测试配置](compose.recovery.yaml)仅允许测试进程读取两个固定的内网样本，使用一秒套接字超时。生产出口规则保持不变。测试进程在首条事务提交后、批次确认前执行 `os._exit(86)`。脚本读取停机快照，将这个测试批次的剩余租约缩短至一秒，等数据库时间超过截止点，再同步启动两个独立进程争抢。直接重跑脚本即可从空库再验。

脚本结束时清理本次项目及临时文件。若宿主进程意外中止，先核对脚本首行的 `k06-` 项目名，使用 `docker compose -p <本次项目名> -f compose.yaml -f docs/testing/i2/141/compose.recovery.yaml --profile harvest down -v --rmi local` 清理对应项目。执行该命令需提供 Compose 解析所需的变量，可沿用脚本的临时配置。

## 实测记录

受测提交 `680b6e8cd2b285a109351cfc8a3e64626633166f`。执行 `python -m pytest -q backend/tests`，341 项通过。Compose 配置、会话与代理检查通过。见[原始清单、恢复前后快照和核对输出](recovery.txt)。容器演练项目 `k06-7cc611a5ca49` 已清理，项目容器、网络、卷与专属镜像均无残留。

| 检查 | 实测结果 |
| --- | --- |
| 单源故障 | Atom 批次 1 首次超时后让 RSS 批次 2 执行。Atom 共四次超时，记录 `failed` 和 `retry_count=3`。恢复后管理员原键重放只产生一条重跑审计，原批次第五次请求成功，新增两份回执。 |
| 真实停机 | RSS 仅请求一次，保存三个输入。首条回执 1 提交后 Worker 退出码 86。HTTPS 列表和帖子 1 详情仍可读，管理员可查原回执。 |
| 租约与抢占 | 首条提交后截止时间为 13:24:17.097377 UTC。仅在测试库缩短至 13:19:26.887087 UTC，过期后两进程仅一个领到原任务 2，新租约截至 13:24:28.689986 UTC。完成后租约为空。 |
| 恢复前后 | 批次键 `scheduled/2026-12-30T13:19:14.369613+00:00`、三份输入快照及已提交引用均未变。首条保留回执、原文与帖子 1。只新增回执 2、3，恢复后地址、原文、版本、公开帖各两条。 |
| 裁定 | 第三条缺链接进入待审，退回后只有当前状态由 `pending` 变为 `returned`。首次结果始终为两条发布、一条待审。 |

[PostgreSQL 并发回归](../../../../backend/tests/intake/test_harvest_recovery.py)另覆盖旧实例迟到写入、等行锁期间租约过期、条目事务中途失效、部分回滚、全量已提交但未确认、持续新任务插队和管理员权限撤回。

本次用隔离订阅样本、数据库快照核对和真实 HTTPS 接口验证。独立测试服务 [#132](https://github.com/laiduo12345/SECourseDesign/issues/132)、任务查询 [#135](https://github.com/laiduo12345/SECourseDesign/issues/135)、独立核对工具 [#136](https://github.com/laiduo12345/SECourseDesign/issues/136) 和任务页面 [#152](https://github.com/laiduo12345/SECourseDesign/issues/152) 尚未联调。
