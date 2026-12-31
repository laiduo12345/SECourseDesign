# QT-06 通知计时 · #157

2026-12-30，受测应用 4775358cb1abe3582a291a3d2a7ffc96b4ba81aa，Windows、Edge 159.0.4402.78 无头前台、Playwright 1.66.1、本机 HTTPS Compose Web/API/PostgreSQL 18。此为开发基线，#144 与 I2 候选版本合入后需按同一命令复跑。

[逐条数据](notifications.csv) 含回复、采纳、结案各 10 个唯一事件。每个事件在收到成功写响应时记录 UTC 起点，两个观察方式共享同一起点。

- auto 在收件箱首次显示对应事件的 DOM 元素时记录观察时间。页面保持前台，4 秒轮询，不刷新页面。30/30 ≤ 10 秒，2858–4401 ms。
- active 在接收账号独立 GET /inbox 返回并匹配事件时记录，不改变页面。30/30 ≤ 10 秒，7–335 ms。
- 各行按 10000 ms 单独判断。12 秒未看到记 not_visible，保留空时间和失败结果。每次原键重放比较回执、单条投递和未读数，本次均一致。答主 A、B 分别得到 5 条采纳通知，每轮答案接口仅一条采纳，第三方改选返回 403。
- 提问者收 A 的回复，奇数轮采纳 A、偶数轮采纳 B；另一名答主举报，版主驳回并结案，举报人收到结果。初次准备样本时发布缺少 X-Draft-Version 返回 422，补上版本后重新建号执行，计时阶段无超时。

## 独立环境复跑

按部署文档准备本地 .env 和 localhost TLS 证书。仅可在空白专用测试项目运行，脚本会注册四个随机账号并赋予其中一人板块 1 的版主权限。需本地 Edge、443 空闲。根目录 PowerShell 执行以下命令，先保留或移走上一轮根目录 CSV，脚本拒绝覆盖。

```powershell
$env:COMPOSE_PROJECT_NAME='devforum2453356g02'
$env:BROWSER_CHANNEL='msedge'
npm install --prefix ../i1-tools playwright@1.66.1
$env:NODE_PATH="$PWD/../i1-tools/node_modules"
docker compose up -d --build --wait web
docker compose exec -T db psql -U postgres devforum -c "INSERT INTO boards(name) SELECT 'G02' WHERE NOT EXISTS(SELECT FROM boards)"
node deploy/g02.cjs
docker compose down
```

输出 notifications.csv，失败退出非零。再次运行需注意同一地址的注册限流窗口。

## 12 月 31 日独立读者页面复测

[本次原始数据](recheck.csv) · 脚本 8f8cd24，应用仍基于 4775358。环境与前次相同，当前 dev 尚未包含 K09，不能替代 I2 候选版本复测。

在每轮通知计时及重放完成后，用独立游客页面打开问题详情，等待对应答案的采纳标记，并断言答案区只有一个标记。10 轮均通过，奇数轮为答案 1，偶数轮为答案 2。收件箱页面全程不手动刷新。30 个独立事件自动可见耗时 816–3921 ms，主动查收 15–341 ms。两种口径各 30 条均在 10 秒内，重放未新增投递，未读数未变化。
