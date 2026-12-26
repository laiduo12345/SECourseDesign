# I1 同源环境 · #66

API 入口已接入。完整启动还需要 #63 的前端和 #64 的迁移入口。backend/requirements.txt 安装 FastAPI、uvicorn、Alembic、同步 SQLAlchemy 和 psycopg。backend/app/main.py 暴露 app，迁移入口在 backend/alembic.ini，空库迁移需初始化受限应用角色和基线。frontend 使用 npm ci、npm test 和 npm run build，产物在 dist。验收前核对上述入口。

复制 .env.example 为 .env。POSTGRES_PASSWORD 设置为独立随机密码。MIGRATION_DATABASE_URL 使用初始化管理员，DATABASE_URL 使用受限业务角色，格式为 postgresql+psycopg://用户:编码后的密码@db:5432/devforum。PUBLIC_ORIGIN 设为实际 HTTPS 源。将对应域名的证书链和私钥放在 deploy/tls/fullchain.pem 和 privkey.pem。不要提交环境文件或密钥。

用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成独立的 CSRF_SECRET，至少 32 字符，同一环境重建时保持一致。不要把输出写入仓库或流水线日志。

Nginx 覆盖 X-Forwarded-For。Uvicorn 只信任该代理在 edge 上的固定地址 WEB_EDGE_IP。若默认网段冲突，同时调整 EDGE_SUBNET、WEB_EDGE_IP 和 API_EDGE_IP，确保两个服务地址不同、属于该网段且未占用。用两个不同源地址通过代理验证注册限流独立计数。

安装 `backend/requirements-dev.txt` 后，可从根目录运行 `python -m deploy.check_compose`。它使用临时配置验证配置传递、真实 API 入口、匿名会话和代理识别，无需启动三服务。

1. 在根目录运行 docker compose config --quiet，随后 docker compose up -d --build --wait。数据库就绪后执行迁移，匿名会话可读后启动 Web。
2. docker compose ps 核对仅 web 发布 443。内部 api:8000、db:5432。用 curl -i https://localhost/api/v1/session 核对 JSON，访问 /api/v1/missing 应为 API 错误。刷新前端详情路由，确认页面可用。
3. 在浏览器注册、登录、刷新。执行 docker compose up -d --force-recreate api web --wait 后验证原账号和样本，再退出。docker compose stop api 时 API 应返回 503 JSON，docker compose start api 恢复。
4. docker compose down 停止并保留 pgdata。测试记录使用提交号、状态码和耗时，剔除 Cookie 与令牌。

应用 CI 与 #53 的设计检查并行。每次构建 API 镜像并运行配置检查和后端测试。前端锁文件就绪后构建 Web 镜像。完整联调以三项入口就绪后的实际启动记录为准。
