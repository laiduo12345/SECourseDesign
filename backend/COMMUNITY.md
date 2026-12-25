# I1 社区模块联调

基于 dev 的 abf50dc。#69 对应 publish，#76 对应 comments、addComment、answers、addAnswer，#81 对应 adopt。接口见 [社区手册](../api/reference/02-community.md)。本模块由 Codex 辅助生成，待成员评审与应用联调。

## 服务端

在 #62 的 FastAPI 入口注册，启动目录为 backend 时：

```python
import community

app.add_exception_handler(community.Rejected, community.error_response)
app.include_router(community.router(engine.begin, require_write_member))
```

engine 是同步 SQLAlchemy Engine。require_write_member(connection, request) 在传入的事务中核验 Origin、会话、撤销状态与 CSRF，返回整数成员 ID。认证失败应直接抛出项目统一异常。接口已经包含 /api/v1 前缀。#64 使用 db/schema.sql 初始化。#67 保存的私稿沿用 posts.id。外链模块可在同一事务内调用 community.publish(connection, member_id, draft_id, key, external=(resource_id, revision))，先完成归并和审核，调用方统一提交或回滚。I2 可通过 adoption/记录编号查到采纳记录，再按 question_id 和 answer_no 查询答主。评论回执保留提及 ID，父评论提供回复对象。

## 客户端

#71 详情页引入 frontend/src/community/Discussion.vue，传入字符串 postId、布尔 question、canWrite、isAuthor 和 #63 封装的 request。request 接受相对路径和 RequestInit，添加 /api/v1、会话与防伪头，保留业务请求键，成功解析 JSON，错误时抛异常。切换登录账号时按账号和帖子 ID 重新挂载组件。正文使用 Vue 文本插值。

## 复测

按 [.github/workflows/i1.yml](../.github/workflows/i1.yml) 安装依赖。TEST_DATABASE_URL 指向名称以 _test 结尾的独立 PostgreSQL 18 数据库。根目录执行 python -m pytest -s backend/tests，逐例创建和清理独立 schema。前端在 frontend 执行 npx vitest run --config vitest.community.ts。测试中的身份由夹具提供。真实登录、跨账号会话撤销、完整页面截图、Compose 重建和远端 CI 记录需要应用入口和流水线联调。
