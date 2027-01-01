# I2 #145　部署、停采与回退验收

[Issue #145](https://github.com/laiduo12345/SECourseDesign/issues/145) · [DEP-01](../../../detail/deployment.md) · [部署指南](../../../../deploy/README.md) · [审批与交付](../../../../deploy/DELIVERY.md)

关联 #16、#24、DEP-T3、NFR-04 和 NFR-07。功能分支验证、授权站点部署和成员复现分开记录。最终发布验收由 #158 负责。

## 已执行的隔离验证

2027-01-01，提交 `9814abeb2a351dd374b998e6f5f3d3f93f4e6d3b`，GitHub 托管 Ubuntu 24.04、Python 3.13、PostgreSQL 18。[application 日志](https://github.com/laiduo12345/SECourseDesign/actions/runs/53087450304/job/164391021064) · [design 和 postgres](https://github.com/laiduo12345/SECourseDesign/actions/runs/53087450305)。以下镜像仅对应本轮演练，真实批准版本以对应推送的 Summary 为准。

| 镜像 | SHA-256 |
| --- | --- |
| API 与 Worker | `20e4643e99282a3d30595593e4eedb55fc6acc0fcd3f1b1bb9a68956e8471e2a` |
| Web | `b4fcd04d2e711122a5789c5fbe765a51ed92c19d22e3eb8a87cc633942efbdce` |
| 数据库 | `d476eb14946f8bdb46d61e914fdba97ba0d471db07f0d96b111235dff4b1489c` |

| 验收点 | 实测结果 |
| --- | --- |
| 构建与启动 | 后端和交付测试 486 项通过。前端测试与构建、两套启动和双层代理通过。Web 以外的三个服务没有宿主端口，API 和 Worker 镜像 ID 一致。功能分支自动跳过交付 |
| 停采与重领 | [受控源](../132/README.md)的两条输入在首条写入后中断。站点仍可读。租约到期重领后，[清单比较](../136/README.md)仅增加一条回执，首条不变，无自动发布。[超时隔离及重放](../141/README.md)通过 |
| 失败回退 | 候选 Web 健康检查故意失败，回到原镜像、原迁移和原服务。转储 176,262 字节，独立库恢复后比对版本、帖子、有效采纳和审计共 52 行一致，迁移号 `0005_i2_placement_approval` |
| 门禁与中断 | 单元测试覆盖错误分支、缺失检查、取消、传输不完整、模板变化、校验不符、过期版本及迁移变化。未以真实线上故障替代这些测试 |

后续提交增加了在线备份、两份独立转储复验和容器峰值记录。复测请从实现 PR 的 Checks 打开同一提交的日志，不沿用上表镜像。Windows 使用本地临时 PostgreSQL 18.7 和 UTC。按本地时区运行曾有时间字符串断言差异，设置 `PGTZ=UTC` 后全套通过，Linux 文件锁由 Linux CI 核对。

## 复现隔离环境

在干净工作树使用 Linux Docker、Compose 2.24.4+、Node 24 和 Python 3.13。按[工作流](../../../../.github/workflows/i1.yml)安装后端依赖与 cryptography，指定专门的空测试库 `TEST_DATABASE_URL`。不要指向演示站。以下命令从仓库根目录执行。

```sh
python -m deploy.check_compose
python -m pytest -q backend/tests deploy/tests
sha=$(git rev-parse HEAD)
export DEVFORUM_API_IMAGE=devforum-api:$sha DEVFORUM_WEB_IMAGE=devforum-web:$sha DEVFORUM_DB_IMAGE=devforum-db:$sha
docker build -f deploy/api.Dockerfile -t "$DEVFORUM_API_IMAGE" .
docker build -f deploy/web.Dockerfile -t "$DEVFORUM_WEB_IMAGE" .
docker pull postgres:18
docker tag postgres:18 "$DEVFORUM_DB_IMAGE"
python -u docs/testing/i2/145/smoke.py
python -m deploy.tests.drill --api "$DEVFORUM_API_IMAGE" --web "$DEVFORUM_WEB_IMAGE" --db "$DEVFORUM_DB_IMAGE"
```

[启动检查](smoke.py)使用临时项目和隔离出口。检查 `DEP-T3`、容器内存、服务数量与无新增公开帖。容器峰值按单个容器生命周期统计，不能相加当作同一时刻的整机峰值。[回退演练](../../../../deploy/tests/drill.py)在独立项目运行真实初始化、转储、故意失败和还原，公网登录与采集改用隔离会话检查。仅清理演练项目的卷。实际域名回访仍需在授权站点验证。

## 授权站点记录

2027-01-01 已核对域名、HTTP-01、HTTPS 证书及续期演练。共用主机使用 Docker Compose 2.26.1，Web 预留回环地址 18445。专属入口已核对主机身份并拒绝空包。首次审批前站点应返回维护状态 503。

- [ ] 记录推送、完整 SHA、审批人、运行链接、实际镜像 ID、迁移号、资源余量、重启次数和既有站点响应。
- [ ] 验证首页、同源会话、登录和详情，停 Worker 后复读，启动后固定 RSS 新批次恰有两条回执、零发布，结束时已停用。
- [ ] 核实[线上样本](../../../../deploy/SAMPLES.md)与真实来源分开。分别记录美团、Go、web.dev、PingCAP、Docker、Microsoft Research 的状态、回执、待审、失败和重试。第三方不可用须单列。
- [ ] 首次上线后由运维人员制作转储并[下载到个人电脑](../../../../deploy/RECOVERY.md)，核验 SHA-256。保留文件名、大小和校验结论，禁止上传转储。
- [ ] 另一成员独立复现，记录人员、提交、结果和遗留项。剔除令牌、口令、私钥、会话及私有内容。满足全部条件后再关闭 #145。
