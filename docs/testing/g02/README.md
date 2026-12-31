# QT-06 通知计时与 AT-05 改选复测 · #157

## 12 月 31 日联合复测

应用与脚本均取自 [2d67638](https://github.com/laiduo12345/SECourseDesign/commit/2d67638202d49c4e788336be4f812752445cf364)，已含 #144 的治理服务和 #167 的操作面板。Windows、无头 Edge 159.0.4402.72、Playwright 1.66.1、本机 HTTPS、生产构建、Uvicorn、PostgreSQL 18.7。Docker 组网未完成，本次在本机独立空库迁移，仅把脚本中的 Compose SQL 调用接到该库。浏览器、业务 API、计时和断言使用同一版代码。后续若发布候选版本有变，按下方命令在对应提交复跑。

[60 行原始记录](integrated.csv) · [浏览器校验摘要](integrated.log.txt) · [计时脚本](../../../deploy/g02.cjs) · [记录与校验](../../../deploy/g02-measure.cjs)

| 通知 | 独立事件 | 前台自动可见 | 主动查收 |
| --- | ---: | ---: | ---: |
| 回复 | 10 | 2841–3887 ms | 9–20 ms |
| 采纳 | 10 | 2834–3896 ms | 11–18 ms |
| 结案 | 10 | 2824–3880 ms | 8–13 ms |

30 个事件按两个口径分别判定，均逐条 ≤ 10000 ms。30 次同键重放均返回原回执，对应事件各投递一次，未读数不变。收件箱保持前台，4 秒轮询，未手动刷新。每个事件以客户端收到成功写回执为共同起点，auto 记录页面中对应事件首次可见的时间，active 记录接收方独立 GET /inbox 返回且匹配该事件的时间。主动 GET 不更新前端状态。

- 提问者接收 A 的回复。奇数轮采纳 A，偶数轮采纳 B，由未被选中的答主举报。版主执行驳回并结案，奇数轮直接结案，偶数轮先核实再结案。两条路径都从结案成功计时。
- 第二轮由提问者从 A 改选 B 后，第三方尝试改回 A，返回 403。前后都只有答案 2 被采纳，采纳历史、请求回执和采纳事件各 2 条。A、B 的采纳事件分别为 adoption/1、adoption/2，两人的未读数均保持 3。独立游客页面逐轮核对唯一采纳标记，最终按事件编号比对两位答主各自的 5 条采纳通知。

## 故障记录与回归

成功提交立即写入两条 pending 记录，再分别更新 observation 和 replay。页面等待上限为 12 秒，超过 10 秒即判超时，未看到时保留空可见时间。重放失败时仍保留观察结果和已取得的未读数。result 仅在观察和重放同时通过时为 pass。收件箱请求错误保留阶段和错误码，避免输出凭据。脚本等待同轮任务全部结束后再因写入异常退出。

运行 `node --test deploy/g02-measure.test.cjs`，4 项通过。覆盖页面超时叠加重放 503、主动查收与重放前读取异常、并发写入部分失败、重放未读数变化与重复事件编号。

## 独立环境复跑

按[部署说明](../../../deploy/README.md)准备本地 .env 和 localhost TLS 证书。仅在空白专用测试项目运行，脚本会注册四个随机账号并配置测试版主。需要本地 Edge、空闲的 443 端口。根目录 PowerShell 执行以下命令。先保留或移走上一轮根目录 CSV，脚本拒绝覆盖。

~~~powershell
$env:COMPOSE_PROJECT_NAME='devforum2453356g02'
$env:BROWSER_CHANNEL='msedge'
npm install --prefix ../i1-tools playwright@1.66.1
$env:NODE_PATH="$PWD/../i1-tools/node_modules"
docker compose up -d --build --wait web
docker compose exec -T db psql -U postgres devforum -c "INSERT INTO boards(name) SELECT 'G02' WHERE NOT EXISTS(SELECT FROM boards)"
node deploy/g02.cjs
docker compose down
~~~

输出 notifications.csv。脚本失败时退出非零。再次运行需注意相同地址的注册限流窗口。

## 历史基线

以下两次基线均使用应用 4775358，Windows、无头 Edge 159.0.4402.78、Playwright 1.66.1、本地 HTTPS Compose Web/API/PostgreSQL 18。两次各计时 30 个独立事件。旧版脚本在首次采纳前测试第三方请求，改选后的验证见上方联合复测。

- 12 月 30 日[逐条数据](notifications.csv)，自动可见 2858–4401 ms，主动查收 7–335 ms。初次准备样本时缺少 X-Draft-Version，发布返回 422，补上版本后重新建号执行，计时阶段无超时。
- 12 月 31 日[独立读者页面复测](recheck.csv)，自动可见 816–3921 ms，主动查收 15–341 ms。10 轮独立游客页面核对唯一标记通过。原始运行所用脚本短提交号无法从仓库核实，留存数据对应的[归档脚本](https://github.com/laiduo12345/SECourseDesign/blob/b09325447e3bd3f80a57f66eeb904c4536dcb8ba/deploy/g02.cjs)可供对照。
