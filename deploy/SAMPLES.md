# I2 线上演示数据与采集检查

[`#145`](https://github.com/laiduo12345/SECourseDesign/issues/145) 在 `https://devforum.wyrnm.top` 的持久库上演示。两个分支共用数据。首次导入、线上定时采集、隔离演练各有独立记录。

## 首次导入与后续升级

[部署脚本](release.py) 在 API 执行完迁移后，从 `/srv` 调用 [online init](../backend/samples/online.py)。它只接受 `db:5432/devforum` 的受限角色 `app` 和上述站点的公开 HTTPS 源。普通 API 和 Worker 启动不导入数据。

1. 服务器负责人在首次部署前准备 `/opt/devforum/seed.key`。文件只含一行独立生成的随机主密钥，例如 32 随机字节编码成的 64 位十六进制串。限制为部署账户本人可读，另行妥善保管。保留原文件，后续升级与恢复不重新生成。
2. [导入器](../backend/samples/online_seed.py) 在同一事务中检查空库、导入样本、校验结果并写入审计标记 `devforum/online/i2/v1`。有标记时保留现有进度、口令和来源设置。无标记的非空库会停止导入，需先核对目标和备份。失败时整笔事务回滚。
3. 首次导入保留 [20 个虚构账号](../db/demo/01_base.sql)、6 个板块、60 篇公开帖及讨论和原有审核历史。另有 9 次有效评价、2 篇已上榜精选和 1 篇待裁定稿。停用的“演示样本（离线）”包含 `demo/i2/first` 批次和两份初始待审回执，其中一条已退回。它不产生外部请求。

线上没有清空入口。禁止在此库调用演示库复位、I1 种子或 I2 测试库复位。需要从固定初态反复验证时，使用[独立样本库](../docs/testing/i2/130/README.md)。

## 负责人取用单个演示账号

每个登录名用独立的 HMAC 输入派生口令，数据库只保存加盐的 Argon2 哈希。主密钥通过标准输入交给部署命令，不写进容器环境变量、镜像、仓库或 Actions。更换主密钥不会修改数据库中的口令，会导致登录检查失败。

仅由服务器运维本人在私有交互终端执行下面的命令。使用已验证的运行中镜像，另启无网络、只读、一次性容器，按需把末尾的 `reader` 换成 `admin`、`moderator` 等[样本登录名](../db/demo/01_base.sql)。结果仅供本人登录，避免录屏、重定向或粘贴到日志。命令显示该账号的初始口令，不修改任何数据。

```sh
key=/opt/devforum/seed.key
api=$(docker ps -q --filter label=com.docker.compose.project=devforum --filter label=com.docker.compose.service=api)
image=$(docker inspect --format '{{.Image}}' "$api") &&
docker run --rm -it --read-only --network none --cap-drop ALL \
  --user "$(stat -c '%u:%g' "$key")" --security-opt no-new-privileges \
  --mount "type=bind,src=$key,dst=/run/secrets/online_seed_key,readonly" \
  -w /srv "$image" python -m backend.samples.online password reader
```

## 真实来源与验收源

六个真实来源首次约在导入后 30 秒到期，之后每 1,440 分钟采集一次。新原文只进审核队列。重复拉取相同待审链接时会复用候选并生成新的批次回执，审核页面需要刷新。缺少有效链接、已退回后再次出现的条目可能产生新候选。已关联的原文可能产生新版本，公开帖保留原批准版本。

| 默认板块 | 来源 | 格式 |
| --- | --- | --- |
| 工程实践 | [美团技术团队](https://tech.meituan.com/rss.xml) | RSS |
| 后端工程 | [Go 官方博客](https://go.dev/blog/feed.atom) | Atom |
| 前端开发 | [web.dev](https://web.dev/static/blog/feed.xml) | RSS |
| 数据库 | [PingCAP TiDB](https://www.pingcap.com/blog/feed/) | RSS |
| DevOps 与部署 | [Docker 官方博客](https://www.docker.com/feed/) | RSS |
| 人工智能 | [Microsoft Research](https://www.microsoft.com/en-us/research/feed/) | RSS |

设置 `HARVEST_HOSTS` 时包含上述域名、`devforum.wyrnm.top` 和实际核准的重定向域名。保留公网地址、证书和响应限制。来源停用后无法批准由它发起的候选。若只需暂停采集，停止 Worker。升级时不会撤销管理员对真实来源的修改。

## 运行检查与复验

下表是 [online](../backend/samples/online.py) 的子命令。部署脚本已按顺序运行各项检查。需要单独复验时，在服务器使用上文的 `api` 容器编号与 `key` 文件路径。冒烟测试会追加批次和回执，请避开部署窗口。

```sh
docker exec -i -w /srv "$api" python -m backend.samples.online read < "$key"
docker exec -i -w /srv "$api" python -m backend.samples.online smoke < "$key"
docker exec -w /srv "$api" python -m backend.samples.online status
```

| 命令 | 核对内容 |
| --- | --- |
| `read` | 请求 HTTPS 首页，用读者账号同源登录，核对会话、公开列表和详情，再退出。停采时也可执行。 |
| `smoke` | 完成 `read`，启用专用[固定 RSS](https://devforum.wyrnm.top/health/feed.rss)，只等一个新的定时批次。两条输入都应待审，新增公开帖为 0。检查结束或检查失败均尝试停用，保留真实批次记录。 |
| `status` | 按首次记录的六个真实来源编号，依次返回最近批次状态、重试次数、首次处理计数和错误类别，不触发采集。 |

成功时输出一行 JSON，`ok=true`。首次 `smoke` 通常为 `reused=0`。两条候选仍待审时复验应为 `reused=2`，同时核对新的 `runId`、`receipts=2`、`published=0`、`disabled=true`。固定源保留给部署验证，不修改地址、不人工批准。遇到进程被强制终止，先核对并停用仍处于启用状态的固定源，确认未完成任务已结束再复验。

真实来源在 `sources` 中单列。`status` 为 `none`、`queued` 或 `running` 时尚无完成结论，稍后用 `status` 再查。错误码 `failureCode` 为 0 表示暂无错误，1 为超时，2 为出口限制，3 为格式错误，4 为网络读取失败，5 为其他错误。第三方站点波动单独记录，排除故障后由管理员[重跑原批次](../docs/testing/i2/141/README.md)。不要只凭固定源通过认定六个真实来源已通过。

## 隔离回归

配置专用 PostgreSQL 18 测试数据库 `TEST_DATABASE_URL`，库名以 `_test` 结尾。在仓库根目录执行以下命令。测试仅访问随机测试模式，使用进程内 HTTP 与离线订阅，不验证外部站点连通性。

```sh
python -m pytest -q backend/tests/db/test_online.py backend/tests/db/test_demo.py backend/tests/db/test_i2_samples.py
```
