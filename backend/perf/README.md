# QT-01 压测与复算

使用 `qt01-v1` 样本，最新列表与组合检索分别预热 60 秒，再以 20 并发持续请求 300 秒。保留所有正式请求，包括截止时仍在传输的请求。实测版本、资源及结论见[测试报告](../../docs/testing/story-acceptance.md#us-06)。

| 受测版本 | 请求方式 | 证据 |
| --- | --- | --- |
| `e1ade73` · I1 最终验收 | 两组均请求 `page=1&limit=20`，同时查询可见总数 | [参数](../../docs/testing/i1/final/qt01/run.json) · [原始记录及预热](../../docs/testing/i1/final/qt01/) · [汇总](../../docs/testing/i1/final/qt01/summary.json) |
| `3538dc0` · 历史记录 | 未传页码，按默认条数取首批 | [参数](../../docs/testing/qt01/run.json) · [原始记录及预热](../../docs/testing/qt01/) · [汇总](../../docs/testing/qt01/summary.json) |

## 复算

在仓库根目录使用装有后端依赖的 Python 3.13 执行 `python -m backend.perf.load_test --recompute docs/testing/i1/final/qt01`。复算历史结果时改用目录 `docs/testing/qt01`。程序从两份正式 CSV 读取计时和请求时记录的校验结果，预热单列。CI 使用小样本验证计时、失败分类、内容校验、边界判定和复算。也可解压 gzip 后手动核算。

- 每行记录发起时间（Unix 纳秒）、端到端耗时（纳秒）、HTTP 状态、当页条目数、失败分类。收到完整响应体后停止计时，再解析 JSON。响应在读取时截断会单列传输错误。未收到 HTTP 状态使用 0。
- P95 为全部正式耗时升序第 `ceil(0.95 × n)` 项。5xx 比例为该组 500 到 599 的状态数除以正式请求数。每组至少 500 条有效记录，P95 不超过 2 秒且 5xx 严格小于 1%。超时、客户端失败、非预期状态及内容错误都会使本次验收无效。
- 最新列表要求首页 ID 从 10000 连续倒序至 9981。组合检索使用板块 4、问答类型、PostgreSQL 标签、中文短词「索引」。每次验证首页共 20 条，编号从 9984 开始每次减 60，逐项核对板块、类型、标签和标题。
- 当前脚本沿用 20 条的样本规模，选择前端提供的 20 条每页选项。额外核对最新列表的 `total=10000` 与组合检索的 `total=167`。后者的命中编号从 24 到 9984，步长 60。总数缺失或错误、结果顺序错误均记作 `mismatch`。

## 从空库重跑

1. 使用独立的空 PostgreSQL 18 数据库，库名以 `_perf` 结尾。按 [部署说明](../../deploy/README.md) 配置受限账号和迁移账号，进入 backend 运行 `python -m alembic upgrade head`。返回仓库根目录运行 `python -m backend.perf.seed`，生成 1000 个无可用密码的合成账号、10 个板块和 10000 条公开帖。样本生成器拒绝重复灌入或清除数据。
2. 启动同一版本的 API 和 HTTPS 反向代理，使用独立目录运行以下命令。示例假设部署版本与本地 HEAD 一致，否则传入实际部署提交。按环境替换入口、资源说明和 CA 路径。已受信任的证书可省略 `--ca`。预检发现空结果或命中不符时停止，输出目录不可覆盖。
3. 正式数据和预热数据分别写入 gzip CSV。缩短时长的调试运行会输出记录并以非零状态结束，不能用作正式结论。若未达标，保留失败目录，并用同一份样本和资源复测。

```powershell
python -m backend.perf.load_test --base https://127.0.0.1:25443/api/v1 --ca ./deploy/tls/fullchain.pem --commit $(git rev-parse HEAD) --resources "本机 14 逻辑处理器 31.5 GiB，单 Uvicorn worker，PostgreSQL 3 CPU 2 GiB" --out ../qt01-new
python -m backend.perf.load_test --recompute ../qt01-new
```
