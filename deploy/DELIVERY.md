# I2 演示站的审批和交付

[主机与证书](SERVER.md) · [应用工作流](../.github/workflows/i1.yml) · [交付工作流](../.github/workflows/deploy-i2.yml) · [验收记录](../docs/testing/i2/145/README.md)

## 首次配置

仅适用于已获准的演示主机。需要 Linux amd64、Python 3.11+、OpenSSH、sudo、Docker Compose 2.24.4+、Nginx 和可用的外网 HTTPS。先完成[站点准备](SERVER.md)。保留现有运维登录途径，安装期间不切换线上应用。确认没有同名 Compose 项目、卷、账号或目录。

1. 在 GitHub 仓库 Settings → Environments 新建 `devforum`。仅允许分支 `dev` 和 `main`，不允许标签。设置唯一必需审核人为 `laiduo12345`，允许本人审核自己触发的部署，关闭管理员绕过。其他仓库复用时，需先修改工作流的仓库条件并重新核对审批人。
2. 在可信的管理终端生成仅用于本站的 Ed25519 密钥对，公钥单独传给主机。将私钥仅放入该 Environment 的 `DEVFORUM_SSH_KEY`。用已核实身份的管理连接核对服务器 SSH **公钥**，按 known_hosts 行格式写入 `DEVFORUM_KNOWN_HOSTS`。非 22 端口时主机字段用 `[主机]:端口`。勿将个人 SSH 密钥、数据库配置或演示账号写进 GitHub。
3. 设置同一环境的变量 `DEVFORUM_HOST`、`DEVFORUM_SSH_PORT`，内容须与上述主机记录匹配。接收用户名固定为 `devforum-deploy`，仅允许指定接收命令，不提供交互登录、端口转发、备份下载或 Docker 组权限。
4. 管理员从复核过的提交提取下列文件，置于主机上仅管理员可写的临时目录，保留相对路径与 LF。核对提交及文件哈希后，在目录内执行一次安装。脚本遇到已存在的专属配置会停止，重复运行前先检查残留，切勿删除线上目录重装。

```sh
# 在可信检出中打包，包名按实际提交记录。只含控制文件。
git archive -o devforum-control.tar HEAD compose.yaml deploy/compose.server.yaml \
    deploy/nginx/inner.conf deploy/nginx/feed.rss deploy/bundle.py deploy/release.py deploy/install.py
# 以下在已核实的主机上执行，当前目录私有，ci.pub 仅含该部署公钥
tar -xf devforum-control.tar
sudo /usr/bin/python3 -I deploy/install.py < ci.pub
```

[安装脚本](install.py) 在主机生成数据库、CSRF 和样本口令所需的随机值，写入 `/opt/devforum/.env` 和 `seed.key`，均为 root 所有、0600。单独保管这些配置的受控副本，转储不含这些文件。主机先验证 Compose 和 sudoers，再启用入口。用专属身份和严格主机校验发送空输入应收到 `missing release header`，此时不应产生版本或容器。随后清除临时密钥和安装副本。

## 部署一次推送

复用工作流时，调用方按名称传递两个 SSH 密钥配置，被调用方在 `workflow_call.secrets` 声明必需项。仅在受审批保护的 `deploy` 作业中读取 `devforum` 的实际值。缺少任一配置将停止传输，日志只显示缺失提示。检查两端声明及环境中的配置名称，勿打印或复制密钥到仓库级别。详见 [GitHub 的复用工作流说明](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)。

1. 向 `dev` 或 `main` 推送。PR 和功能分支仅验证。检查 [application](../.github/workflows/i1.yml) 的默认与采集配置、中断恢复和回退演练是否均通过。只有成功的目标分支推送才会打包该次 Web、API 和 PostgreSQL 镜像。Worker 复用 API。产物保留 5 天。
2. [gate](check_ci.py) 查询同一仓库、分支、提交对应的推送，确认 [design 和 postgres](../.github/workflows/verify.yml) 均成功。若检查取消、失败、缺失或等待超时，停止。已获准的部署任务会再次核对。
3. 打开该次 Actions 运行，在 Summary 核对分支、完整提交、迁移号、三份镜像 ID、包校验值和验证链接。确认当前演示允许短暂停写，再选择 Review deployments → devforum → Approve and deploy。拒绝或保持待审均不会传包。不要沿用已过期或已被新版本替代的任务，必要时重新运行整个工作流并重新审批。发布到 main 另需遵守[发布 PR 规则](../docs/project-operation-rules.md)。
4. 获批任务按当前运行的 artifact ID 下载、核对 SHA-256，再通过严格校验主机的 SSH 连接传送。[接收器](bundle.py) 核验分支、提交、文件清单、大小、校验值、磁盘、内存及 Nginx 配置。首次需至少 512 MiB 可用内存，更新需 256 MiB。这是保护其他站点的最低余量，仍需观察上线期间的峰值。
5. [部署程序](release.py) 用主机固定模板启动，通过 Compose 项目和文件锁保护共用数据库。旧运行号不能覆盖已上线的新版本。记录运行摘要和主机返回的镜像 ID，首次成功后按[运维步骤](RECOVERY.md)另存首份备份。在[样本说明](SAMPLES.md)中核对线上记录。

## 控制文件变更

### 核对跨主机镜像标识

经典 Docker 镜像存储可用镜像配置的摘要作为 ID。本站的 Docker 29 使用 containerd，加载同一份归档后可能返回外层 [OCI 清单](https://github.com/opencontainers/image-spec/blob/main/manifest.md)的摘要。仅凭两串 ID 不同不能判定内容发生了变化。也不能凭标签相同放行。

当 ID 不同时，主机需要可用的 `ctr` 和 Docker 的本地 `moby` 命名空间。[部署程序](release.py) 按实际 ID 读取清单并重算 SHA-256，要求其 `config.digest` 与受测 ID 一致。随后核对配置文件原始字节的摘要、Linux amd64 平台和运行时根文件系统每一层的顺序。检查导入镜像、回退版本以及运行中的 API、Web 和 Worker 时使用同一规则。数据库仍按首次导入后的本机 ID 固定。

若任一内容缺失或不匹配，保留失败记录。不要改写发布清单、关闭镜像校验或用其他构建替代。运维恢复时先核对 GitHub 审批、运行号、尝试次数、完整提交和镜像包摘要，再核对主机原始清单、配置文件、数据库版本和切换标记。仅在确认与已批准构建完全一致后恢复该次发布，记录人工恢复和工作流的各自结果。

### 更新主机控制文件

日常应用更新自动交付。涉及 `bundle.FILES` 内的任一文件时，主机上旧模板会主动拒收。管理员需要复核新旧版本、迁移兼容性及旧版回退条件，确认没有部署在执行，备份旧 `control` 目录，在私有暂存目录核对与该提交一致的所有控制文件后再切换。不要替换 `.env`、`seed.key`、`current` 或历史发布目录。宿主 Nginx、定时任务、账号和密钥分别维护。重新审批前检查空输入拒收、配置、现有站点及剩余空间。

如果升级失败，先看该次 Actions 最后一条阶段记录与 `pending.json` 状态。按[回退流程](RECOVERY.md)区分旧库兼容、迁移已改变和首次上线三种情况。勿公开环境、完整日志或转储。
