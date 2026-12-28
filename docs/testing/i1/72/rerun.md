# I1 首演本机复现 · #72

脚本在本机为两种宽度分别创建空库，运行双账号流程，自动保存截图和 `results.json`。使用新的输出目录即可复现[候选版本的实测结果](README.md)。[环境脚本](../../../../deploy/i1_demo.py) · [浏览器步骤](../../../../deploy/i1_browser.py)

## 在已验收的 Windows 电脑上复跑

确认 Docker Desktop 已启动。在仓库根目录打开 PowerShell，执行下列命令即可重新构建候选版本并从空库测试。输出放在仓库旁的新目录，保留首跑材料。若没有相应的浏览器缓存或 Python 依赖，请改用下节的安装步骤。

```powershell
$env:I1_CHROMIUM = "$env:LOCALAPPDATA\ms-playwright\chromium_headless_shell-1243\chrome-headless-shell-win64\chrome-headless-shell.exe"
$out = "../I1-72-rerun-$(Get-Date -Format yyyyMMdd-HHmmss)"
python -m deploy.i1_demo --ref 7a99e34dffbb3a0168443a453f106e8ecf3ec7cf --out $out
if ($LASTEXITCODE -ne 0) { throw '复跑未全部通过，请保留当前结果和失败步骤' }
Get-Content -Encoding UTF8 -Raw "$out/results.json" | ConvertFrom-Json | Select-Object commit,passed,cleanup
```

## 在新环境安装并运行

在包含上述脚本的仓库根目录操作。需要 Git、Python 3.11 及以上、可运行 Linux 容器的 Docker 和支持 `!override` 的 Docker Compose。首次构建需要获取基础镜像和依赖。下例使用 PowerShell，无需在宿主机安装 PostgreSQL、Node.js 或配置业务数据库。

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

已有依赖和浏览器时可以直接执行最后四行，并先指定 `$ref`。使用现有独立 Chromium 时，可用 `$env:I1_CHROMIUM` 指向该浏览器可执行文件的绝对路径。Linux 或 macOS 可使用虚拟环境中的 `python -m deploy.i1_demo --ref 7a99e34dffbb3a0168443a453f106e8ecf3ec7cf --out ../I1-72-rerun`。输出目录必须尚未创建，防止混入上次截图。

### 脚本执行过程

1. 用 `git archive` 导出指定提交的应用文件。脚本本身从当前本地分支运行。用临时自签名证书、随机口令与独立网络构建 API 和 Web，只有 Web 映射到本机回环地址的随机 HTTPS 端口。测试浏览器仅在隔离上下文中接受该证书。
2. 每个宽度启用新数据卷。迁移后先核对成员、帖子、板块均为零，再在 API 容器的 `/srv` 目录执行 `python -m backend.samples.i1` 和 `python -m backend.samples.i1 --verify`。甲乙两个账号都通过页面新注册，另开游客上下文。
3. 甲保存带唯一关键词、标签和代码块的半稿。乙按稿号和关键词查找，确认不能读写。甲退出后重启数据库，保持数据卷，强制重建 API 和 Web。甲重登、从草稿箱打开同一份稿件并续写。
4. 甲先尝试缺板块发布，再补齐并发布。脚本等待后端成功提交，丢弃首次响应，点击页面上的“重试发布”。乙按关键词和标签检索并打开原帖。最后用已退出的会话分别重放原请求和尝试发布另一份字段齐全的私稿。
5. 每轮结束自动清理本轮容器、网络和数据库卷。结束时移除该随机项目的应用镜像及临时目录，保留输出目录。若进程被强制终止，先按启动日志中的随机项目名核对 `docker compose ls -a` 和带该项目标签的资源，仅清理本次运行生成的资源。

## 核对结果

- 查看 `results.json`，核对完整提交号、样本版本、两个 `width`、各轮与总计的 `passed` 以及 `cleanup`。镜像标识记录在 `persistence` 中。重新构建的镜像 ID 可能与首跑不同，同一次重建前后必须一致。
- 对照 `author-saved` 与 `author-restored` 截图。每轮内的稿号、版本、草稿状态和内容摘要应一致，数据库启动时间改变，API 和 Web 容器编号均改变。两轮间关键词、容器编号和内容摘要会不同。
- 对照 `reader-private`、`missing-board`、`response-lost`、`reader-search`、`reader-detail`。记录仅一篇原帖、缩进与换行完整、发布流水和回执各增加一条、退出后两次请求均为 401。保留失败记录，复测使用新目录。

记录阻塞项、未测项、已知限制和失败复测情况，示例见[首演验收报告](README.md)。仅保留脱敏证据，不附 Cookie、口令、令牌或私钥。脚本不会操作 GitHub 或创建标签。
