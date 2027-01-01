# 在共用 Nginx 主机上接入 DevForum

适用于 `https://devforum.wyrnm.top`。原有 [Compose](../compose.yaml) 仍可单独部署，默认在 Web 容器内处理 TLS。共用主机额外加载 [服务器配置](compose.server.yaml)，由已有 Nginx 按域名转发。所有站点变更都在获准后执行。

| 请求路径 | 入口 | 检查点 |
| --- | --- | --- |
| 浏览器访问网页或 `/api/v1/` | 宿主 Nginx 443 → 127.0.0.1:18445 → Web 80 | 浏览器保持同源 HTTPS，前端路由可刷新 |
| Web 请求 API | edge 网络 → API 8000 | 未知 API 返回 JSON 404。API 不可用时返回 JSON 503 |
| API、Worker 访问 PostgreSQL | data 内网 → db 5432 | API、Worker 和数据库都不发布宿主端口 |
| Worker 验证固定订阅 | 公开 HTTPS → `/health/feed.rss` | 只提供两条静态测试内容，无测试控制接口 |

## 1　先检查主机和资源

使用 Linux x86_64、支持 `!override` 的 Compose 2.24.4+、已部署的宿主 Nginx 和带 webroot 插件的 Certbot。核对授权域名解析，确认从公网可以访问现有入口的 80、443。不要为容器新增公网端口。

1. 确认 Nginx 已在 `http` 中包含 `/etc/nginx/conf.d/*.conf`，该域名尚未被其他站点使用。记录现有站点的可用性和状态码。将旧的专属站点文件备份到 include 目录外，保留原权限。没有专属文件时记录为首次接入。
2. 用 `ss -ltn` 检查回环端口 18445，用 `ip route` 和 Docker 网络配置检查网段冲突。默认 edge 网络为 `10.239.83.0/28`。若修改网段，同时调整 `WEB_EDGE_IP`、`API_EDGE_IP` 和 `DEVFORUM_PROXY_IP`。最后一个值是宿主转发连接在 Web 容器看到的可信对端，默认是该网桥的网关 `10.239.83.1`。
3. 运行 `free -m`、`df -h /opt /var/lib/docker`、`docker stats --no-stream`，记录变更前的余量。可用内存约 650 MiB 只代表规划时的一次采样。服务器不现场构建镜像，不同时运行两套应用。确认镜像导入、旧版本保留和备份有足够空间，检查现有业务的资源余量。若空间、内存或配置不满足，暂停切换，保留旧服务。

## 2　先验证域名，再启用 TLS

以下命令在仓库根目录或包含已复核模板的目录执行。只操作 DevForum 专用站点，主机已有的全局配置和其他站点保持原样。若 Nginx 配置检查失败，不执行重载，按第 5 节恢复。

```sh
sudo install -d -m 0755 /var/lib/devforum/acme/.well-known/acme-challenge
sudo install -m 0644 deploy/nginx/http-only.conf /etc/nginx/conf.d/devforum.conf
sudo nginx -t && sudo systemctl reload nginx
```

首次申请前在验证目录创建临时标记，从另一台能访问公网的机器核对 HTTP 200 和原文，核对后删除这个标记。若仍由其他站点响应，先处理 DNS、反向代理或网络配置。已有有效证书的升级无需再安装 HTTP 临时站点。

```sh
sudo certbot certonly --webroot -w /var/lib/devforum/acme -d devforum.wyrnm.top
sudo certbot certificates --cert-name devforum.wyrnm.top
sudo install -m 0644 deploy/nginx/devforum.conf /etc/nginx/conf.d/devforum.conf
sudo nginx -t && sudo systemctl reload nginx
```

按 Certbot 显示的证书名称和实际路径核对完整链与私钥位置。未启动 Web 时，专属站点尚不能提供业务服务。证书、私钥只在宿主机使用。公共入口的 80 端口保留 [HTTP-01 验证路径](https://letsencrypt.org/zh-cn/docs/challenge-types/)，其他请求重定向到本站 HTTPS。

演示主机上的 Certbot 路径为 `/opt/certbot/bin/certbot`，上文命令请换成该绝对路径。先核对 `systemctl list-timers --all` 和 cron，避免重复安排。本机使用[专属服务](nginx/devforum-renew.service)和[定时器](nginx/devforum-renew.timer)，每日上午和下午各检查一次，仅在成功续期后检查配置并重载。

```sh
sudo install -m 0644 deploy/nginx/devforum-renew.service deploy/nginx/devforum-renew.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now devforum-renew.timer
sudo /opt/certbot/bin/certbot renew --cert-name devforum.wyrnm.top --no-directory-hooks \
    --dry-run --run-deploy-hooks --deploy-hook '/usr/sbin/nginx -t && /usr/bin/systemctl reload nginx'
```

核对演练成功、重载通过，其他站点的域名、证书和原有响应无变化。续期演练不会替代实际证书的有效期检查。

## 3　接入已获批的版本

按[部署指南](README.md)准备受限的站点配置和接收入口。两条分支共享同一个 Compose 项目与数据卷。持久配置与各次发布目录分开保存。

| 配置 | 约定 |
| --- | --- |
| `PUBLIC_ORIGIN` | `https://devforum.wyrnm.top`，不加路径、尾斜杠或内部端口 |
| `DEVFORUM_WEB_PORT` | 默认 `18445`。修改时同步调整宿主模板中的 `proxy_pass` |
| `HARVEST_HOSTS` | `devforum.wyrnm.top,tech.meituan.com,go.dev,web.dev,www.pingcap.com,www.docker.com,www.microsoft.com`。重定向到其他主机须先核实并另行批准 |
| `DEVFORUM_API_IMAGE`、`DEVFORUM_WEB_IMAGE`、`DEVFORUM_DB_IMAGE` | 发布入口根据已验证镜像设置，Worker 共用 API 镜像。数据库首次部署后固定版本 |

宿主代理覆盖客户端传入的地址标头。[内层 Web 模板](nginx/inner.conf) 只接受指定对端传入的 `X-Real-IP`，再将解析出的客户端地址传给只信任 Web 的 API。内层的 `inner.conf`、`feed.rss` 由镜像以只读方式挂载，公开的静态 RSS 文件必须允许 Nginx 工作进程读取。勿将主机证书目录、会话和部署密钥挂入 Web。

## 4　验证站点和后台采集

- 核实 `https://devforum.wyrnm.top/`、前端深层链接、同源登录、列表、详情及未知 API 路径。验证真实客户端地址被正确区分。只记录状态、数量和请求编号，不保留会话响应、完整访问日志或私有内容。
- 用 `docker ps --format '{{.Names}} {{.Ports}}'` 复查宿主端口。Web 只应发布到 127.0.0.1。用 `docker stats --no-stream` 在启动、迁移、登录、阅读、采集期间采样并记录最大观察值，同时检查宿主可用内存、OOM 和重启次数。若现有站点响应异常或资源不足，按[恢复流程](RECOVERY.md)中止或回退。
- 从 Worker 核对固定订阅经过公网 DNS、HTTPS 和常规订阅出口策略返回未压缩 RSS。若云主机不能回访自身公网域名，记录真实失败，保留出口限制。公网不启动 #132 测试服务。固定源仅验收时启用，结束后停用。6 个真实来源逐个核对首轮采集结果，第三方服务暂时不可达时单列状态与复测记录。
- 容器日志使用 Docker `local` 驱动，每个服务最多保留 3 份约 10 MiB 的轮转文件。按主机策略清理过期的脱敏诊断副本。勿清理其他站点日志、数据库卷、回退镜像或独立备份。

## 5　恢复宿主入口

若 DevForum 站点配置变更失败，将第 1 节保存的原文件恢复至原位置。首次接入且没有旧版时，只将本次新增的 `devforum.conf` 移出 include 目录。执行 `sudo nginx -t && sudo systemctl reload nginx`，复查原有站点。若有先前可用的应用版本，先按恢复流程复核数据库兼容性、恢复原镜像与相应配置。不要用删除持久卷或强制数据库降级来完成回退。

## 开发机与 CI 隔离检查

先准备同一次构建的两个应用镜像和 PostgreSQL 18 镜像，Python 3.11+ 需安装 `cryptography>=42`。以下命令在仓库根目录运行，镜像名使用本机实际标签。

```sh
export DEVFORUM_API_IMAGE=devforum-api:ci
export DEVFORUM_WEB_IMAGE=devforum-web:ci
python -u docs/testing/i2/145/smoke.py
```

加 `--config-only` 仅核对两套 Compose 配置，不能视作运行验证。完整脚本使用临时证书、随机项目和独立数据卷，采集出口位于隔离网络。第一轮验证默认与采集配置、#132 两条输入的中断恢复及 #136 清单核对。第二轮使用双层 Nginx 复验站点模板和 #141 的超时隔离、并发重领及回执重放。清理仅针对本轮临时项目。
