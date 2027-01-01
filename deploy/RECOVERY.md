# I2 自动升级、备份与回退

[部署入口](README.md) · [共用 Nginx](SERVER.md) · [部署设计与验收条件](../docs/detail/deployment.md) · [执行脚本](release.py)

运维人员在获准的 Linux 主机上维护 `/opt/devforum`。两条分支共用 Compose 项目 `devforum` 和现有 PostgreSQL 18 卷。一次部署只使用一组已批准的镜像。运维 SSH 身份用于备份和人工恢复，Actions 的接收入口没有下载备份的功能。

## 1　核对当前版本

| 位置 | 用途 |
| --- | --- |
| `.env`、`seed.key` | 由管理员保管，权限 0600。主密钥为至少 32 个无空格的随机可打印 ASCII 字符。两者不进入镜像或备份包 |
| `releases/<运行号>-<重试号>/` | 经校验的镜像清单、Compose 和站点内部配置。镜像导入后可清理传输副本 |
| `current` | 指向最近一次完成冒烟验证的目录。首次成功前不存在 |
| `database-image` | 首次启动的数据库镜像 ID。专用标签为 `devforum-db:site-devforum`。应用更新不会升级 PostgreSQL 或重建原数据库 |
| `.deploy.lock`、`pending.json` | 两分支共用的进程锁和切换标记。异常中断留下标记后，新任务拒绝继续 |
| `backups/` | 目录权限 0700。每次已有库升级前生成独立的 PostgreSQL 自定义格式转储与 SHA-256 校验文件 |

以下命令仅供持有主机运维权限的成员使用。在已成功上线的站点执行。若发现 `pending.json`，先按第 4 节检查，不能假定运行中的容器已切回 `current`。

```sh
site=/opt/devforum
active=$(readlink -e "$site/current") || exit 1
version=$(basename "$active")
export DEVFORUM_API_IMAGE="devforum-api:run-$version"
export DEVFORUM_WEB_IMAGE="devforum-web:run-$version"
export DEVFORUM_DB_IMAGE=devforum-db:site-devforum
devforum_compose() {
    docker compose --env-file "$site/.env" -p devforum \
        -f "$active/compose.yaml" -f "$active/deploy/compose.server.yaml" \
        --profile harvest "$@"
}
devforum_compose ps
devforum_compose exec -T db psql -X -U postgres -d devforum -Atc 'SELECT version_num FROM alembic_version'
```

仅需暂停采集时，停止 Worker，保留各个来源原来的启停配置。已提交条目保留原回执。中断的运行在租约到期后按原批次重领。恢复后核对运行号、输入清单、新增回执与原帖数量。

```sh
devforum_compose stop -t 45 worker
devforum_compose exec -T -w /srv api python -m backend.samples.online read < "$site/seed.key"
devforum_compose start worker
devforum_compose exec -T -w /srv api python -m backend.samples.online status
```

## 2　升级与备份

接收端从 `releases/` 加载通过校验的包，锁定本次更新，拒绝已部署的运行号和过期操作。可以重试同一运行的更高重试号。先验证新旧镜像 ID、配置、现有迁移版本和目标迁移链。若旧版无法识别当前库，切换前停止。已知的[迁移降级](../db/README.md)可能删除业务字段。

升级时先停 Worker 并验证 HTTPS 页面，再停 Web 和 API。记录未结束批次号后，以 `pg_dump -Fc` 生成转储，使用 `pg_restore` 解码全档至空设备，最后生成校验文件。首次空库无需转储。备份失败时停止升级并尝试恢复原服务。此阶段存在短暂停写和网页不可用的维护窗口，避开正在进行的课堂演示。

接着启动 API 完成迁移，核对当前迁移版本，执行幂等的初始化检查。启动 Web，通过同源登录、列表与详情检查后再启动 Worker，验证固定订阅源。全部通过后原子更新 `current`。

## 3　Windows 下载与异机恢复

首次上线并通过冒烟验证后，在服务器上手动制作首份在线备份。后续也可随时按需执行。该命令只允许系统管理员运行，不开放给 Actions 的部署密钥。

```sh
sudo /usr/bin/python3 -I /opt/devforum/control/deploy/release.py --root /opt/devforum --backup-current
```

`--backup-current` 和 `--release` 互斥，共用部署锁。正在部署、有未完成标记、没有已成功上线的版本、配置权限异常、数据库镜像或迁移号不符时，备份会中止。正常执行时保持 Web、API 和 Worker 运行，使用 `pg_dump` 获取一致性快照，完整解码检查通过后生成校验文件。确认命令成功退出，并记下 `backup` 事件中的文件名。

在线备份日志中的 `counts=pre_dump_sample` 表示转储前的即时采样。并发写入可能让这些计数与快照不同。升级前的自动备份使用 `counts=writers_stopped`，计数来自暂停写入后的数据库。

电脑须已通过 OpenSSH 核对服务器主机身份，个人运维账号能读取服务器私有备份。选择仅本人可读、位于仓库外的目录。脚本使用本机现有 SSH 配置，不要求将个人密钥上传到 GitHub。以下 `devforum-ops` 是个人 SSH 配置中的别名示例。

```powershell
.\deploy\Download-Backup.ps1 -Server devforum-ops
```

默认获取最新已完成的备份，保存到 `$HOME\DevForumBackups`。可用 `-Destination` 指定绝对路径，或用 `-Backup` 指定已有的 `日期T时间Z-运行号-重试号.dump` 文件名。临时副本的 SHA-256 与服务器记录一致后才改为正式文件名。同名文件内容不同会中止。首次上线后及后续发布前，至少下载并验证一份可独立恢复的副本。

在个人电脑上使用独立临时容器复核，预先准备受信任的 PostgreSQL 18 镜像。下列检查不挂载业务卷，不连接主机网络。将 `$dump` 改为已验证的实际路径。容器使用随机名称和临时口令，退出时只停止本次创建的容器。

```powershell
$dump = (Resolve-Path -LiteralPath '.\verified.dump').Path
$name = 'df-restore-' + [guid]::NewGuid().ToString('N')
$previousPassword = $env:POSTGRES_PASSWORD
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
try {
    $container = docker run --pull never --rm -d --network none --name $name -e POSTGRES_PASSWORD -e POSTGRES_DB=restore postgres:18
    if ($LASTEXITCODE -ne 0) { throw '无法启动隔离容器' }
    try {
        for ($i = 0; $i -lt 60; $i++) {
            docker exec $container pg_isready -h 127.0.0.1 -U postgres -d restore
            if ($LASTEXITCODE -eq 0) { break }
            Start-Sleep -Seconds 1
        }
        if ($LASTEXITCODE -ne 0) { throw '数据库未就绪' }
        docker cp $dump "${container}:/tmp/archive.dump"
        if ($LASTEXITCODE -ne 0) { throw '转储复制失败' }
        docker exec $container pg_restore -U postgres -d restore --exit-on-error --no-owner --no-privileges /tmp/archive.dump
        if ($LASTEXITCODE -ne 0) { throw '恢复失败' }
        docker exec $container psql -X -v ON_ERROR_STOP=1 -U postgres -d restore -c "SELECT version_num, (SELECT count(*) FROM resource_versions) AS versions, (SELECT count(*) FROM adoptions WHERE ended_at IS NULL) AS active_adoptions, (SELECT count(*) FROM audit_logs) AS audits FROM alembic_version"
        if ($LASTEXITCODE -ne 0) { throw '复核失败' }
    } finally {
        docker stop $container
    }
} finally {
    $env:POSTGRES_PASSWORD = $previousPassword
}
```

核对备份时的迁移号，抽查原文、采纳和审计关联标识。对于升级前暂停写入的备份，还应核对原文版本数、当前采纳数和审计数与日志一致。在线备份的即时采样仅供诊断，以隔离恢复后的快照计数为准。记录备份时刻、复验耗时和核对人。只共享脱敏结论。保留至少一份已验证的独立副本，密钥及其他配置需由负责人另行保管。

## 4　失败处理

| 情况 | 服务状态与操作 |
| --- | --- |
| 校验、传输、前置检查失败 | 旧版保持运行。核对提交、镜像、网络和空间后重试 |
| 新版验证失败，数据库仍在旧版已验证的迁移号 | 停掉失败版本的三个应用服务，恢复旧目录对应的镜像，验证 HTTPS 和 Worker。原工作流仍报告失败，`current` 不变 |
| 迁移号改变、无法查明或回退本身失败 | 保留 `pending.json` 和转储，人工介入。先确认暂停 API、Worker 和站内写入。保留故障库，执行隔离恢复与差异核对 |
| 首次部署失败 | 保留数据卷，停止该版本应用容器，按[站点恢复](SERVER.md)撤回入口或保持维护状态。恢复后重新提交获批版本 |

**处理未完成标记。** 先确认已经没有正在运行的部署，再核对 `pending.json` 记录的旧版、目标版本及原迁移号。只读检查实际容器镜像与数据库版本。状态不明时，保留现场，禁止盲目删除标记、强制降级、清空业务库或删除卷。

若需要从备份切换，先在独立 PostgreSQL 18 实例恢复并检查差异。记录备份后产生的回执和写入，人工决定保留或补录方式，取得负责人确认后再安排维护窗口。使用受限的应用账号和独立迁移账号复核权限，确保原库仍可找回，才将恢复好的数据切换到服务使用的逻辑库名。用对应旧版镜像和配置先启动 API、Web，验证登录、阅读、原文、采纳和审计，再启动 Worker。核对服务和 `current` 一致后归档标记及复核记录，恢复自动发布。

**日志清理。** 服务器配置使用本地轮转日志。保留当前与上一版目录及镜像、未解决的失败现场和已验证的独立备份。只清理已确认不再使用的单次传输副本、过期项目日志及更早的明确版本，不执行跨项目清理。不得公开配置原文、令牌、Cookie、主密钥、业务备份或私有正文。

## 5　隔离回退演练

在专用 Linux CI 主机安装后端开发依赖，使用同一批已构建镜像。命令从仓库根目录执行。

```sh
python -m pytest -q deploy/tests/test_release.py
python -m deploy.tests.drill --api "$DEVFORUM_API_IMAGE" --web "$DEVFORUM_WEB_IMAGE" --db "$DEVFORUM_DB_IMAGE"
```

演练使用独立的临时项目和数据库卷。它让候选 Web 的健康检查失败，核对上一版恢复、未提交新版本标记，再在线备份并确认运行容器未更换。分别校验升级前备份和在线备份的摘要，在同一临时容器的两个独立数据库中恢复并比较关联记录。该测试只访问回环 HTTP，外部 HTTPS、固定源和真实站点的验证单独记录。
