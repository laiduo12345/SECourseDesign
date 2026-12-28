# ADR-01　浏览器端

[评审记录](../design/review.md)　·　[决策目录](README.md)　·　[系统架构](../design/architecture.md)

## 选了什么

浏览器端采用 Vue 3、TypeScript 和 Vite 构建单页应用。Vue Router 按需加载页面，把可分享的筛选条件保存在 URL 中。Pinia 管理跨页面的会话摘要，口令和会话令牌不写入持久化状态。

## 为什么

社区和审核后台可以共用接口类型、表单反馈和安全的 Markdown 渲染逻辑。成员从筛选列表进入帖子再返回时，地址中的筛选条件可以还原列表。首版重点验证 360 和 1280 CSS 像素宽度下的搜索、投稿、外链推荐和举报流程。

## 放弃了什么

团队已选定 Vue 3，不再并行维护 React 实现。首版由浏览器渲染页面，放弃服务端直接输出完整首屏的能力。若后续明确需要服务端渲染，再评估 Nuxt 及其额外运行进程。

---

相关需求　[NFR-05](../requirements-traceability-v1.md#nfr-05) · [NFR-03](../requirements-traceability-v1.md#nfr-03)
