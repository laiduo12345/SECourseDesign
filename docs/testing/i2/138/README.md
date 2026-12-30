# I2-K03　跨入口查重和采集分流

[执行单 #138](https://github.com/laiduo12345/SECourseDesign/issues/138) · [故事 #14](https://github.com/laiduo12345/SECourseDesign/issues/14) · [故事 #15](https://github.com/laiduo12345/SECourseDesign/issues/15) · [DD-02](../../../detail/intake.md) · [K01 来源约定](../130/README.md) · [用例](../../cases.md)

## 接入和复验

接收函数 [accept_item](../../../../backend/app/intake/harvest.py) 只读取已经提交的采集清单。Worker 在网络读取、解析及清单事务结束后调用。每个输入使用单独的 PostgreSQL READ COMMITTED 事务，调用者负责提交或回滚。

```python
from backend.app.intake.harvest import accept_item

with engine.begin() as db:
    receipt = accept_item(db, run_id, input_key)
```

- 按 `(run_id, input_key)` 锁定 `harvest_items` 行，用任务外键确定来源。快照中的 `title`、`originalUrl`、`summary`、`authorName`、含时区的 `publishedAt`、`source`、技术领域 `domain` 及字符串 `boardId` 原样保留。摘要、作者与时间可缺省。原始链接保留在输入记录中，采集候选对外只显示通过校验的规范链接。
- 主地址或已确认别名优先关联，待审地址复用候选。新地址按照 DD-02 做相似度比较。自动发布要求当前来源已启用、策略为 `auto`、信誉至少 80、领域和默认板块与快照一致、标题和链接有效、没有存疑标记或相似命中。上游可用 `qualityOk: false` 标注质量存疑，未提供该标记时仍检查基础资料。缺链接时按输入键独立待审。停用来源不能通过单项审核。
- 只有同一来源的主地址可追加版本。若成员或种子先发布，首次关联该主地址的采集回执确定后续更新来源，公开署名保持原样。标题、摘要、作者和发布时间均相同时复用版本。帖子始终指向已批准的 `public_revision`。
- 新版 Worker 在快照中保存订阅协议和地址的 `feedFingerprint`，派发前检查订阅是否被替换。人工批准前再次锁定来源并比对指纹。旧快照没有指纹，仍能检查来源启停，无法据此追溯地址是否变化。
- 异址查重同时覆盖最新版与当前公开版，每篇原文只保留相似度较高的一项，同分优先公开版。部署前按[数据库说明](../../../../db/README.md)升级到 `0003_i2_match_revision`，匹配标题按该次命中的版本读取。
- 自动审计使用 `taskKey=harvest/{run_id}`。发布审计关联帖子与回执，待审及关联操作按回执追踪。人工裁定保留经办人和关联任务号。重放返回当前结果，首次统计沿用 `initial_outcome`。

按 [隔离环境说明](../130/README.md) 准备 Python 3.13、依赖和独立 PostgreSQL 18 的 `TEST_DATABASE_URL`（库名以 `_test` 结尾）。测试在随机模式建表，无需复位演示库。在仓库根目录运行：

```sh
python -m pytest -q backend/tests/intake/test_harvest_intake.py
python -m pytest -q backend/tests
```

## 可复验结果

[采集接收测试](../../../../backend/tests/intake/test_harvest_intake.py) 直接固化标准化条目，复用真实 URL 策略、会话、数据库和管理接口。以下数值分别来自独立初态。

| 用例或风险 | 动作与断言 |
| --- | --- |
| AT-01、IT-04 全新地址 | 一名成员、一份种子、同一采集输入的两个执行者同时提交。产生 1 个地址、1 篇原文、1 个版本、1 篇帖子、3 份回执和 3 条审计。全部重放后不变。 |
| AT-01、IT-04 已有地址 | 预置一篇原文和一条评论后重复上述并发。仍为 1 篇帖子、1 条原评论，含基线共 4 份回执和 4 条审计。再提交同源更新后版本为 1、2，公开引用仍为 1。 |
| AT-02 | 80 分自动源发布到常规列表，95 分人工源待审，精选共 0 篇。79 分、停用、领域或板块不符、质量存疑和缺链接分别留有待审依据。缺链接拒绝通过，可退回。 |
| AT-07 | 与基线同题的成员推荐和采集稿使用不同地址，无摘要，均待审。前者确认重复，别名指回原帖。后者批准一次并保留来源和署名。审核后首次结果仍为 pending，当前结果为 published。 |
| AT-10 | 从 ABCDE 独立起测。ABCDEF 命中 4/5 送审，ABCDEFG 为 4/6，正常发布。 |
| 版本和可见性 | 两个批次并发传入相同更新，只追加一次。别名、他源不追加版本。新版摘要未进入公开搜索。隐藏后重放和新关联都不返回帖子编号，普通成员不能读采集回执。 |
| 更新后的 AT-07 | 初始标题 ABCDE，采集新版改名后再从成员与采集入口异址提交。旧版或新版单独命中、两版都命中但分数有高低、同分共五组。修复前会漏判公开版或在后续更新后显示错误标题。修复后均为一篇公开帖、两份待审候选，每份保留一项匹配，第三次采集不改变匹配标题和分数。 |
| 来源和异常字段 | 订阅地址被替换后，带旧指纹的候选批准返回 409，重放仍待审，可以退回。指纹一致时允许人工批准。采集快照中的空推荐理由不再导致审核列表读取失败。 |
| 升级和回退 | 从 0002 带旧匹配升级到 0003，旧版本号留空，失效的版本号由外键拒绝。回退到 0002 后匹配和分数仍在。再次升级不会推断旧证据。 |
| 失败回滚 | 分别在新文和更新路径注入审计写入失败，检查原文、版本、帖子、回执与审计计数全部不变。解除故障后重试一次成功。 |

此处验证从持久化清单到回执的流程。实际拉取和解析由 [#137](https://github.com/laiduo12345/SECourseDesign/issues/137)、[#131](https://github.com/laiduo12345/SECourseDesign/issues/131) 负责，批次查询由 [#135](https://github.com/laiduo12345/SECourseDesign/issues/135) 负责。补链和批量裁定留给 [#140](https://github.com/laiduo12345/SECourseDesign/issues/140)。

Codex 辅助实现、测试和记录。人工评审和验收意见见关联 PR。
