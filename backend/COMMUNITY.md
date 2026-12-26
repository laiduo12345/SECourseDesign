# I1 社区模块联调

#69 对应 publish，#74 对应 editPost、deletePost，#76 对应 comments、addComment、answers、addAnswer，#81 对应 adopt。路径及响应见[社区手册](../api/reference/02-community.md)。

## 服务端

[应用工厂](app/factory.py) 已挂载发布、作者修订与删除、讨论和采纳路由，启动方式见[后端说明](README.md)。HTTP 写入从当前会话确定操作者，先锁成员，再锁稿件或公开帖，锁后在同一事务中复验会话与处置状态。回执、业务变更和成功流水由调用方统一提交或回滚。

已有库先应用 [#74 升级脚本](../db/upgrades/074_post_version.sql)。#68 读取公开帖时应将 `posts.post_version` 映射为详情的 `version`。最新、板块、搜索和原链接均需检查 `publication_state = 'public'`。当前自动化测试覆盖数据库公开行、讨论区读写和发布回执，列表及详情 HTTP 接口待 #68 联调。

#78 可在完成资格、归并和审核检查后，调用 `community.publish(connection, member_id, draft_id, key, external=(resource_id, revision))`。模块位于 `backend/app/community`，同级业务包使用 `from .. import community`。外链稿使用 #67 的原稿编号。该方法不提交事务。内部调用方负责输入的授权，HTTP 路由不接受客户端传入成员编号。

采纳事件键为 `adoption/{adoptionId}`。I2 可按采纳记录的题号与题内序号定位当时的答主。同键重放只返回历史回执。评论回执保留提及 ID，父评论保留回复关系。

## 客户端

#71 编辑和删除时带上详情中的版本，见[重试约定](../api/README.md#重试和幂等性)。修订响应体保留 `postId`，请求封装需要读取 `X-Post-Version` 响应头或重新获取详情。删除成功为 `204`，没有 JSON 响应体。遇到版本冲突应提示作者重新确认，避免自动覆盖新内容。

#71 详情页引入 `frontend/src/community/Discussion.vue`，传入字符串 postId、布尔值 question、canWrite、isAuthor 和 #63 封装的 request。request 接受相对路径和 RequestInit，添加 /api/v1 前缀、会话与防伪头，保留业务请求键，成功解析 JSON，错误时抛出异常。切换账号时按账号和帖子 ID 重新挂载组件。

答案的 nextCursor 包含当前采纳版本，调用方原样传回。翻页期间若发生改选，旧游标会收到 422 STALE_CURSOR。组件丢弃此前的分页结果并从头重读一次，持续变化时显示重试提示。采纳结果以最新答案列表为准。仅同一次未确认的采纳复用请求键，改选或确认生效后重新发起会使用新键。

## 复测

按 [CI 配置](../.github/workflows/i1.yml) 安装依赖。TEST_DATABASE_URL 指向名称以 _test 结尾的独立 PostgreSQL 18 数据库。在仓库根目录执行 `python -m pytest -q backend/tests`，逐例创建和清理独立 schema。只看社区模块及尚未接入的操作时执行 `python -m pytest -qs backend/tests/community`。在 frontend 目录执行 `npx vitest run --config vitest.community.ts`。

集成测试通过真实应用工厂执行注册、登录、锁等待期间退出和旧回执重放。并发竞争与事务回滚测试使用独立数据库连接。组件测试使用模拟请求。完整详情页、实际浏览器及三服务重建仍需 #63、#64、#71 联调。
