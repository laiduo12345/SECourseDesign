# QT-01 · 最新列表与组合检索

2026-12-27 在同一 API 提交 [3538dc0](https://github.com/laiduo12345/SECourseDesign/commit/3538dc0550010d3a510ef589991c0a36a4362524) 上分组运行 [压测程序 ada1f80](https://github.com/laiduo12345/SECourseDesign/commit/ada1f80)。使用固定样本 qt01-v1，每组独立预热 60 秒，然后 20 个并发客户端连续请求 300 秒。正式阶段所有请求均保留，包括结束时仍在传输的请求。两组均满足 NFR-01。

| 入口 | 预热次数 | 正式次数 | 完整匹配 | P95 | 5xx 比例 | 超时或客户端失败 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 最新列表 | 7,340 | 20,892 | 20,892 | 383.4348 ms | 0% | 0 |
| 组合检索 | 4,183 | 21,130 | 21,130 | 356.3721 ms | 0% | 0 |

[配置和查询参数](../../docs/testing/qt01/run.json) · [两组原始记录及单独预热文件](../../docs/testing/qt01/) · [机器可读汇总](../../docs/testing/qt01/summary.json)

## 复算

在仓库根目录使用装有后端依赖的 Python 3.13 执行 `python -m backend.perf.load_test --recompute docs/testing/qt01`。程序只读取两份正式 CSV，重新计算并显示指标。CI 使用小样本验证计时、失败分类、边界判定和复算。也可解压 gzip 后手动核算。

- 每行记录发起时间（Unix 纳秒）、端到端耗时（纳秒）、HTTP 状态、当页条目数、失败分类。收到完整响应体后停止计时，再解析 JSON。响应在读取时截断会单列传输错误。未收到 HTTP 状态使用 0。
- P95 为全部正式耗时升序第 `ceil(0.95 × n)` 项。5xx 比例为该组 500 到 599 的状态数除以正式请求数。每组至少 500 条有效记录，P95 不超过 2 秒且 5xx 严格小于 1%。超时、客户端失败、非预期状态及内容错误都会使本次验收无效。
- 最新列表要求首页 ID 从 10000 连续倒序至 9981。组合检索使用板块 4、问答类型、PostgreSQL 标签、中文短词「索引」。每次验证首页共 20 条，编号从 9984 开始每次减 60，逐项核对板块、类型、标签和标题。

## 从空库重跑

1. 使用独立的空 PostgreSQL 18 数据库，库名以 `_perf` 结尾。按 [部署说明](../../deploy/README.md) 配置受限账号和迁移账号，进入 backend 运行 `python -m alembic upgrade head`。返回仓库根目录运行 `python -m backend.perf.seed`，生成 1000 个无可用密码的合成账号、10 个板块和 10000 条公开帖。样本生成器拒绝重复灌入或清除数据。
2. 启动同一版本的 API 和 HTTPS 反向代理，使用独立目录运行以下命令。替换入口、部署版本、资源说明和本地 CA 路径。已受信任的证书可省略 `--ca`。预检发现空结果或命中不符时停止，输出目录不可覆盖。
3. 正式数据和预热数据分别写入 gzip CSV。缩短时长的调试运行会输出记录并以非零状态结束，不能用作正式结论。若未达标，保留失败目录，并用同一份样本和资源复测。

```powershell
python -m backend.perf.load_test --base https://127.0.0.1:25443/api/v1 --ca ./deploy/tls/fullchain.pem --commit 3538dc0550010d3a510ef589991c0a36a4362524 --resources "本机 14 逻辑处理器 31.5 GiB，单 Uvicorn worker，PostgreSQL 3 CPU 2 GiB" --out ../qt01-new
python -m backend.perf.load_test --recompute ../qt01-new
```

本机为 Core Ultra 5 225H，14 个逻辑处理器，31.5 GiB 内存。Docker Desktop 可用 14 CPU、15.4 GiB 内存，运行 Nginx TLS 和 PostgreSQL 18.4（3 CPU、2 GiB，数据在 tmpfs）。Windows 宿主运行单进程 Uvicorn、Python 3.13.7 和本机压测客户端。API 经受限账号连接数据库。测量包含本机 HTTPS、代理和完整响应传输。同期有其他开发测试负载，结果只对应本机固定样本，不能直接推算生产环境容量。
