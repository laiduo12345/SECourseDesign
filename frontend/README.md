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

`/` 的查询参数与列表接口一致。最新、板块和问答共用 PostsView。筛选提交时更新地址，翻页只使用已提交的条件。进入详情时仅在内存记录返回位置、焦点和已加载页数，返回时重新读取对应页。变更可见性后，重新访问详情会先清空旧内容，再校验目标帖子。

详情路由名为 `post`，参数为字符串 `postId`。讨论组件挂载在正文下方，问答帖包含独立答案与采纳区。编辑器预览和阅读页均可使用 `src/components/MarkdownBody.vue` 的 `source` 参数。原始 HTML 和图片不会执行或加载，链接限制为 HTTP(S)。

在 Chromium 上通过 HTTPS 验证 1280 和 360 像素宽度。按板块、标签和关键词命中 25 条同刻发布的样本，连续加载两页无重复。键盘进入最后一条后返回，两档滚动位置分别恢复为 4047 和 5178 像素。将独立公开样本改为隐藏后刷新，页面显示不可用且旧正文已清空。截图见 [I1 验收目录](../docs/testing/i1/)。

## 作者修订与删除（#74）

详情页仅向原作者提供编辑和删除入口。`PostManagement.vue` 和投稿页共用 `PostFields.vue` 的标题、正文输入。版主只能在本人同时管辖的两个板块间转移帖子，管理员可选择全部板块。服务端在提交时复查权限。外链帖可只修改标题和标签，正文留空时保留原内容。

编辑和删除使用打开弹窗时的 `Post.version`。切换标签页不会刷新正在编辑的表单。同一请求在响应丢失后重试，沿用原 `X-Post-Version` 和 `Idempotency-Key`。若其他窗口已修订，页面保留本次输入，等待作者确认刷新，避免直接覆盖。删除后回到原列表并重新查询，从直链进入时返回首页。

运行 `npm test -- src/community/PostManagement.spec.ts` 验证权限、取消、冲突、重试和导航。浏览器复验使用 HTTPS、两个独立账号和游客，在 1280 与 360 像素宽度检查[编辑表单](../docs/testing/i1/74-edit-360.png)、[版本冲突](../docs/testing/i1/74-conflict-1280.png)和[删除确认](../docs/testing/i1/74-delete-360.png)。修订后，原帖地址不变，旧标题独有词命中 0 条，新标题独有词命中原帖 1 条。确认删除返回 204，最新、板块和搜索均无该帖，原地址返回 404。
