# DevForum 前端

在 frontend 目录使用 Node 24。首次安装执行 `npm ci`。运行 `npm run types` 从仓库契约重新生成 `src/api/schema.d.ts`，再运行 `npm test` 和 `npm run build`。CI 检查重新生成后没有差异。生成物与锁文件一并提交，镜像只需执行安装和构建。

## 同源开发

按 [后端说明](../backend/README.md) 启动 API，并把后端 PUBLIC_ORIGIN 设置为 `https://localhost:5173`。在前端终端设置本地受信任的 localhost 证书与私钥。浏览器访问的协议、域名和端口必须与 PUBLIC_ORIGIN 完全一致。也可直接使用 [部署环境](../deploy/README.md)。

```powershell
$env:DEV_CERT = (Resolve-Path ../deploy/tls/fullchain.pem).Path
$env:DEV_KEY = (Resolve-Path ../deploy/tls/privkey.pem).Path
npm run dev
```

默认代理目标为 http://127.0.0.1:8000，可通过 DEV_API 修改。DEV_PORT 用于调整前端端口。未提供证书时 HTTP 仅适合查看公开内容。

## 页面接入

应用先读取游客或成员会话，再挂载路由。登录、注册使用同一表单，登录后轮换防伪令牌，退出后清空成员组件并重新读取游客会话。会话信息仅存在内存中。登录失效或切换回当前标签页时更新状态。错误响应不会触发自动重复写入。

- 在 `src/router/index.ts` 挂载页面。首页允许游客访问，`/submit` 为登录后的投稿入口。外链稿件的私有笔记随草稿保存，公开摘要仅随本次推荐提交。
- 投稿页和草稿箱都能打开 `/receipts` 查询本人的推荐。外链草稿的 `/receipts/drafts/:draftId` 仅显示该稿件的回执。响应丢失时可用原键重试，重载页面后也可从上述入口找回已提交的结果。打开回执详情时重新查询原帖可见性。
- `useSession().memberId` 是字符串或 undefined。需要登录的页面设置 `meta.memberOnly`。公开帖子详情按 `/posts/:postId` 接入。
- 通过 `apiRequest<Schema['Post']>('/posts/1')` 读取数据。传入 Discussion 的 request 使用同一个函数。仅要求幂等键的业务调用 `writeOptions`，同一意图重试保留键，变更内容或确认成功后换键。

## 阅读页面与组件

`/` 的查询参数与列表接口一致。社区和知识库共用 PostsView。精选使用榜单顺序，关注仅向成员开放，外链按类型筛选。桌面端可直接选择板块和标签，两端都可打开「筛选」组合查询。按 `/` 聚焦搜索框，输入时和弹窗中不触发该快捷键。筛选提交时回到第一页，地址保留当前页码和每页条数。总数来自当前可读数据，内容变动可能改变页内顺序。进入详情时仅在内存记录返回位置和焦点，返回时只重读目标页。变更可见性后，重新访问详情会先清空旧内容，再校验目标帖子。

账号菜单提供个人主页、草稿、回执和退出入口。收件箱位于 `/inbox`，治理工作区位于 `/inbox#governance`，仅向版主和管理员展示。管理员还可从这里进入外链管理。

详情路由名为 `post`，参数为字符串 `postId`。讨论组件挂载在正文下方，问答帖包含独立答案与采纳区。编辑器预览和阅读页均可使用 `src/components/MarkdownBody.vue` 的 `source` 参数。原始 HTML 和图片不会执行或加载，链接限制为 HTTP(S)。

讨论区使用 `Discussion.vue`，按账号与帖子编号重新挂载。传入 `postId`、`question`、`canWrite`、`isAuthor` 和 `request`。答案和主评论独立按页读取。楼内默认展示两条回复，展开后按页读取该楼。答案页带有最新采纳位置，点击定位时重新确认采纳标记。原游标接口仍以 `422 STALE_CURSOR` 提示采纳变化。

## 作者修订与删除

详情页仅向原作者提供编辑和删除入口。`PostManagement.vue` 和投稿页共用 `PostFields.vue` 的标题、正文输入。版主只能在本人同时管辖的两个板块间转移帖子，管理员可选择全部板块。服务端在提交时复查权限。外链帖可只修改标题和标签，正文留空时保留原内容。

编辑和删除使用打开弹窗时的 `Post.version`。切换标签页不会刷新正在编辑的表单。同一请求在响应丢失后重试，沿用原 `X-Post-Version` 和 `Idempotency-Key`。若其他窗口已修订，页面保留本次输入，等待作者确认刷新，避免直接覆盖。删除后回到原列表并重新查询，从直链进入时返回首页。

运行 `npm test -- src/community/PostManagement.spec.ts` 验证权限、取消、冲突、重试和导航。浏览器实测见[测试报告](../docs/testing/story-acceptance.md#浏览器与数据库回归)。
