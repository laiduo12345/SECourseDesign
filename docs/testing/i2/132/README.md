# I2-L02 可控订阅测试服务

[#132](https://github.com/laiduo12345/SECourseDesign/issues/132) · Story #14/#16 · NFR-04 / NFR-08 · IT-02 / QT-08

实现：[backend/tools/feed_fixture_server.py](../../../../backend/tools/feed_fixture_server.py)，测试：[test_feed_fixture_server.py](../../../../backend/tests/tools/test_feed_fixture_server.py)。服务仅依赖标准库，不连接业务库、不访问外部站点、不需要凭据，默认只绑定 `127.0.0.1`。

## 启动与数据入口

```powershell
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
& $python -m backend.tools.feed_fixture_server --host 127.0.0.1 --port 8765
```

| 地址 | 初始响应 |
| --- | --- |
| `http://127.0.0.1:8765/rss` | 可被 L01 解析的 RSS，2 条，`Fixture RSS v1` |
| `http://127.0.0.1:8765/atom` | 可被 L01 解析的 Atom，2 条，`Fixture Atom v1` |
| `http://127.0.0.1:8765/slow` | 默认延迟 1 秒后返回 RSS；延迟可调 |
| `http://127.0.0.1:8765/bad` | 未闭合的无效 XML，L01 抛出 `InvalidFeed` |

控制接口接收 JSON，不计入源的请求次数。版本号可用整数 1、2 或字符串 `"1"`、`"2"`、`"v1"`、`"v2"`。布尔值、小数等非法值返回 400，原设置与计数保持不变。

进程内使用 `FixtureServer().start()` 时，调用关闭接口并等待服务线程退出即可重新绑定同一端口。命令行模式等待进程结束即可。

```powershell
# 切换同一来源到版本 2；再请求 /rss 可看到标题与条目内容变化
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/_control/version -ContentType application/json -Body '{"source":"rss","version":2}'

# 选择场景：慢源延迟 0.25 秒；坏源恢复为正常 RSS
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/_control/scenario -ContentType application/json -Body '{"source":"slow","scenario":"slow","delay":0.25}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/_control/scenario -ContentType application/json -Body '{"source":"bad","scenario":"ok"}'

# 查看请求计数 / 状态；复位内容、场景、延迟和计数
Invoke-RestMethod http://127.0.0.1:8765/_control/counts
Invoke-RestMethod http://127.0.0.1:8765/_control/state
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/_control/reset -ContentType application/json -Body '{}'

# 停止服务并释放端口；也可在前台按 Ctrl+C
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/_control/shutdown -ContentType application/json -Body '{}'
```

## 复跑结果

```powershell
& $python -m pytest -q backend/tests/tools/test_feed_fixture_server.py
```

2026-12-31 本地实跑 **5 passed**：正常 RSS/Atom 可解析、`/rss` 版本切换后内容变化、`/bad` 故障恢复、`/_control/reset` 恢复初始内容和计数、慢源 1 秒延迟期间正常源立即完成、`/_control/shutdown` 后端口不再接受连接。响应摘要和计数/复位记录均在测试中核对，无真实凭据。
