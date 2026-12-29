# 双账号投稿、检索与重启恢复

[#72](https://github.com/laiduo12345/SECourseDesign/issues/72) 的两组实测均从空库开始。作者重新登录后读回同一份私稿，读者在发布前不可见，发布重试只产生一篇帖子。

[结果与环境明细](evidence/results.json) · [本机复现命令](#复现方法) · [环境脚本](../../../../deploy/i1_demo.py) · [浏览器脚本](../../../../deploy/i1_browser.py)

## 测试范围

应用提交 [7a99e34](https://github.com/laiduo12345/SECourseDesign/commit/7a99e34dffbb3a0168443a453f106e8ecf3ec7cf)，从 Git 归档构建。Windows、Docker Engine 29.9.2、Compose 5.6.1、PostgreSQL 18.7、Chromium 153 无头模式。每轮新建空卷，装载 `i1-db-sample-2026.12-v1` 并校验。脚本摘要、镜像和环境明细见 [results.json](evidence/results.json)。

受测提交的两项 CI 检查 [I1 application](https://github.com/laiduo12345/SECourseDesign/actions/runs/52303123209) 与 [DevForum verification](https://github.com/laiduo12345/SECourseDesign/actions/runs/52303123392) 均成功。浏览器脚本独立于 CI 执行。

## 演示步骤和实测结果

甲为作者，乙为读者，两人各自注册并登录，游客使用第三个浏览器上下文。两轮均使用真实 Nginx、FastAPI、PostgreSQL 和编译后的前端。下表所有结果在两个宽度下均通过。

| 步骤 | 实测结果 | 360 像素 | 1280 像素 |
| --- | --- | --- | --- |
| 1. 注册并保存半稿 | 样本有 7 个账号。甲注册后为 8，重复注册返回 409 且仍为 8，乙注册后为 9。甲保存标题、标签和 Python 代码块，不填板块。游客发布返回 401 | [甲保存](evidence/360-author-saved.png) | [甲保存](evidence/1280-author-saved.png) |
| 2. 乙按编号读取、改写并检索 | 草稿读取、替换和公开直链均返回 404。编辑页无私稿内容，关键词命中 0 条，甲回读原稿不变 | [乙检索](evidence/360-reader-private.png) | [乙检索](evidence/1280-reader-private.png) |
| 3. 甲退出，重启数据库并重建应用 | PostgreSQL 进程重启，API 和 Web 由相同镜像创建新容器。甲重登后从草稿箱打开原稿，完整 API 响应与重建前相等 | [甲重登](evidence/360-author-restored.png) | [甲重登](evidence/1280-author-restored.png) |
| 4. 不填板块尝试发布 | 焦点移到板块，并显示“请选择板块”。接口独立验证返回 422，稿件版本、内容和公开帖数不变 | [缺项](evidence/360-missing-board.png) | [缺项](evidence/1280-missing-board.png) |
| 5. 续写、补齐并重试 | 正文续写后从版本 1 更新到 2。后端完成发布并返回 200 后，脚本丢弃首次响应。页面重试沿用原键和版本，同样返回 200，发布流水和成功回执各只增加 1 条 | [响应丢失](evidence/360-response-lost.png) | [响应丢失](evidence/1280-response-lost.png) |
| 6. 乙按关键词和标签查找 | 仅命中 1 篇，打开 `/posts/9`。逐字核对最终 Markdown 和代码块缩进、换行 | [检索](evidence/360-reader-search.png) · [原帖](evidence/360-reader-detail.png) | [检索](evidence/1280-reader-search.png) · [原帖](evidence/1280-reader-detail.png) |
| 7. 甲退出后重放 | 退出前旧会话可读取另一份完整私稿。退出后重放原发布请求和尝试发布该私稿均返回 401。公开帖数从发布前的 5 变为 6，重放后仍为 6，另一稿仍私有 | [结果](evidence/results.json) | [结果](evidence/results.json) |

## 结果与限制

两轮分别核对容器重建、数据库进程重启和草稿完整响应。重启前后草稿摘要一致，发布流水和回执各增加一条。两轮均无阻塞项，脚本结束后自动清理测试卷。

使用 Chromium 模拟视口和临时自签名证书，未覆盖实体手机及其他内核。响应丢失由测试工具在服务端提交后模拟。数据库保留原卷，不涵盖备份恢复。外链、问答与压测见[测试报告](../../story-acceptance.md)。

## 复现方法

使用 Git、Python 3.11 及以上、支持 `!override` 的 Docker Compose 与 Linux 容器。在仓库根目录执行 PowerShell 命令。应用取自指定提交，脚本取自工作树。

```powershell
$ref = '7a99e34dffbb3a0168443a453f106e8ecf3ec7cf'
git cat-file -t $ref
docker compose version
python -m venv .venv
$env:I1_CHROMIUM = $null
.\.venv\Scripts\python.exe -m pip install playwright==1.64.1 cryptography==46.0.5
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
$out = "../I1-72-rerun-$(Get-Date -Format yyyyMMdd-HHmmss)"
.\.venv\Scripts\python.exe -m deploy.i1_demo --ref $ref --out $out
if ($LASTEXITCODE -ne 0) { throw '复跑未全部通过，请保留当前结果和失败步骤' }
Get-Content -Encoding UTF8 -Raw "$out/results.json" | ConvertFrom-Json | Select-Object commit,passed,cleanup
```

已有独立 Chromium 时可跳过浏览器安装，在执行脚本前设置 `$env:I1_CHROMIUM` 为其绝对路径。Linux 或 macOS 在安装同一套依赖后使用虚拟环境的 `python -m deploy.i1_demo --ref 7a99e34dffbb3a0168443a453f106e8ecf3ec7cf --out ../I1-72-rerun`。每次使用新输出目录。

脚本使用独立网络、随机本机端口和专用卷，正常结束后清理。若被强制中断，按启动日志中的随机项目名核对 `docker compose ls -a`，仅清理该项目的资源。

## 核对结果

- 查看 `results.json`，核对完整提交号、样本版本、两个 `width`、各轮与总计的 `passed` 以及 `cleanup`。镜像标识记录在 `persistence` 中。重新构建的镜像 ID 可能与首跑不同，同一次重建前后必须一致。
- 对照 `author-saved` 与 `author-restored` 截图。每轮内的稿号、版本、草稿状态和内容摘要应一致，数据库启动时间改变，API 和 Web 容器编号均改变。两轮间关键词、容器编号和内容摘要会不同。
- 对照 `reader-private`、`missing-board`、`response-lost`、`reader-search`、`reader-detail`。记录仅一篇原帖、缩进与换行完整、发布流水和回执各增加一条、退出后两次请求均为 401。保留失败记录，复测使用新目录。

保留失败与复测记录，说明阻塞项、未测项和限制。证据不得包含令牌、口令、私钥或 Cookie。
