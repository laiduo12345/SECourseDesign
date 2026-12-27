# 公开阅读与检索 · I1-07

使用 [后端启动步骤](README.md) 迁移数据库。匿名请求与登录请求均走同源 `/api/v1`。响应禁止缓存。下面的命令在仓库根目录运行，数据库使用独立的 `TEST_DATABASE_URL`。

```sh
python -m pytest -q backend/tests/reading backend/tests/intake/test_public_reading.py
```

- `GET /catalog` 返回板块、已被公开帖使用的标签及启用的来源名称和编号。投稿可以输入新标签，私稿独有的标签不出现在目录中。成员手填的来源也可按名称查询。
- `GET /posts?entry=board&boardId=1&q=命中&kind=question&tag=命中一&quality=normal&limit=20` 返回 `items` 和可选 `nextCursor`。同一条记录须满足所有过滤条件。作者页使用 `authorId`，来源使用 `source`。所有 ID 都是十进制字符串。
- 常规入口为 `latest`、`questions` 和 `board`。按 `publishedAt` 或 `sort=updated` 的更新时间倒序，同刻按编号倒序。仅精选榜单可用 `rank`。关注入口要求登录。把返回的游标原样传给 URLSearchParams，保持筛选、排序和每页条数不变，末页没有游标。
- `GET /posts/3` 重新查公开状态。不可读统一返回 404。正文使用 `bodyMarkdown`，外链只返回公开版本摘要。前端通过 `originalUrl`、`attribution`、`reason` 展示可用的原文、署名与推荐理由。问答和讨论使用独立的评论、答案接口。

固定测试样本在 [test_reading.py](tests/reading/test_reading.py)。同一时间发布三条记录，按标题、正文和两个标签命中同一关键词。每页一条返回编号 3、2、1。标签命中两次仍只展示一条。另有五种不可见状态和两个不同的原文版本。
