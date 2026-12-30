# I2-K02 采集任务与独立进程

[执行单 #137](https://github.com/laiduo12345/SECourseDesign/issues/137) · [手动采集](../../../../api/reference/03-intake.md#op-harvest) · [采集设计](../../../detail/intake.md) · [部署设计](../../../detail/deployment.md) · [测试用例](../../cases.md)

## 启停

按[常规部署](../../../../deploy/README.md#常规配置)准备证书与配置。默认启动 web、api、db。需要采集时，在 `.env` 中设置 `HARVEST_HOSTS`，逐个填写经批准的公开订阅主机与重定向主机，使用逗号分隔、ASCII 域名，不填协议、路径、端口或通配符。空名单拒绝启动 worker。来源还必须由管理员启用。

```sh
docker compose up -d --build --wait
docker compose --profile harvest up -d --wait worker
docker compose --profile harvest ps
docker compose --profile harvest logs --tail 20 worker
docker compose --profile harvest stop worker
```

worker 使用 API 的同版镜像、独立连接池与受限应用账号。它只加入 data 和 egress，不暴露端口。升级前应在当前批次结束后停止采集，先重建 API 并完成迁移，再启动同版 worker。异常中断后的过期租约重领、按原任务补缺和超时自动重试由 [#141](https://github.com/laiduo12345/SECourseDesign/issues/141) 跟进。

## 可复验行为

| 场景 | 判断依据 |
| --- | --- |
| FR-08、FT-04 定时调度 | 每次扫描锁住最多 100 个到期且启用的来源，跳过已锁行。同一来源以原到期时间的 UTC 表示作为轮次键。按扫描时间和当前周期设置下一次，停机错过多轮时合并为一次。手动触发不改变定时周期。 |
| FR-09 管理员手动触发 | `POST /api/v1/sources/{sourceId}/runs` 校验会话、来源、防伪令牌、管理员角色和请求键。成功返回 202 和 `runId`、`status`。同一操作者、目标和请求键返回同一任务的当前状态。新键遇到停用源返回 409。任务与审计同事务写入，领取后发现已停用则不发请求。 |
| NFR-03 出口 | 仅允许 HTTP 80 和 HTTPS 443。每跳重查名单和全部解析地址，混入非公开地址即拒绝。连接固定已核对的地址，TLS 使用原主机名验签。最多 3 次重定向，拒绝 HTTPS 降级、带用户信息的地址及压缩响应。DNS 和套接字单次等待各限 5 秒，Linux 进程对整次读取限时 20 秒。每跳正文最多 2 MiB，状态行、响应头、分块长度行及尾部字段合计最多 256 KiB。 |
| QT-08 故障隔离 | 领取事务提交后才请求、解析。每批最多 1000 项，禁用 DTD。清单内各条 JSON 快照的 UTF-8 字节总数最多 8 MiB，计入重复的作者和来源信息，超限则整批拒绝入库。错误只写该批次的脱敏原因，不打印外部正文与异常原文。空清单可完成，坏格式不阻断其他来源。 |
| UC-09 条目交接 | `harvest_items` 以任务号和条目标识为主键。标识优先采用 GUID 或 Atom ID，其次使用原文地址，缺链接时使用标题、作者和时间的组合，统一取 SHA-256。相同标识的数据冲突会拒绝整份清单。保存标题、原文链接、作者、UTC 时间、摘要、来源名、技术领域及默认板块，未知字段省略。 |

[worker.tick](../../../../backend/app/harvest/worker.py) 可注入固定时间、离线拉取和解析函数。现有 [RSS / Atom 适配](../../../../backend/app/harvest/feed.py) 覆盖 K01 样本，供 [#131](https://github.com/laiduo12345/SECourseDesign/issues/131) 对接。接口为 `parse(xml_bytes, protocol) -> {input_key: 字段字典}`。同批清单一次提交，随后每条独立事务调用 [#138](https://github.com/laiduo12345/SECourseDesign/issues/138) 的 `app.intake.harvest.accept_item(db, run_id, input_key)`。单独部署 K02 时，非空批次在固化后留在 `running`，释放租约，后续扫描不会重复读取。安装接收模块并重启后，进程接续已有清单，处理成功再标记 `completed`。

每条快照用 `feedFingerprint` 记录采集时的协议与订阅地址指纹，不复制订阅地址或其中的凭据。进程在每条派发事务中持有来源共享锁并检查指纹。只修改显示名时保留旧快照继续处理。如果地址或协议变更，或已有清单缺少指纹，批次保留清单并记录失败，未处理条目不会按新配置发布。

## 复验记录

从仓库根目录执行。后端测试需 Python 3.13、[开发依赖](../../../../backend/requirements-dev.txt) 和专用 PostgreSQL 18 的 `TEST_DATABASE_URL`，库名以 `_test` 结尾。隔离演练另需 Docker Compose 2.24.4+ 与 Python 的 `cryptography>=42`。

```sh
python -m pytest -q backend/tests/intake/test_harvest.py backend/tests/intake/test_egress.py
python -m deploy.check_compose
python docs/testing/i2/137/smoke.py
```

- 30 项自动测试通过。固定时钟下两个扫描者只建 1 单，两个执行者同时领取空订阅仅拉取 1 次，同一管理员并发重放仅建 1 单。旧周期 30 分钟，更新到 45 分钟后按最新周期排下轮。普通成员被拒，停用和未到期来源不拉取。出口测试使用模拟 DNS、传输与 HTTP 响应，无需访问公网。
- 采集期间改订阅地址、接续清单前改协议，均保留 3 条快照，派发 0 条。只改名仍可接续。模拟 DNS 阻塞后另一来源正常读取，迟到的解析结果未发起连接。正常分块响应可读，分块元数据超限或 Atom 共用作者导致清单过大时拒绝处理。
- [隔离脚本](smoke.py) 创建随机 Compose 项目、一次性卷与本机随机 HTTPS 端口，结束只清理本次项目。默认三个服务启动通过。实测 API 与 worker 镜像同为 `sha256:feda49f5261ede0971a13fef73accb32c880843d583e0c6db29cc5ff266f1001`，API、db 和 worker 各自的宿主端口数均为 0。重建时镜像编号可能变化。
- [演练配置](compose.smoke.yaml) 在隔离内网提供固定 HTTP 文件，只给测试进程注入限定三个路径的拉取函数。错误文件、RSS、Atom 各收到一次请求，停用源 0 次。批次 1 记录“订阅格式错误”，批次 2 和 3 分别保存 3 项和 2 项并等待接收。停机后通过真实 HTTPS 注册和登录两个账号，发帖、查列表、读详情、评论及收件箱查收均成功。
- 以上演练未访问第三方公网订阅，未以其他同学尚待集成的来源配置、解析、测试源或查询页面代替本单测试。完整收录和恢复另在相应执行单联验。
