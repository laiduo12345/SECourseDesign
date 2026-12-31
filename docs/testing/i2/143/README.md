# I2-K08 精选榜单、个人过滤与降权复核

[#143](https://github.com/laiduo12345/SECourseDesign/issues/143) · FR-11、FR-13 · AC-03 · [AT-03](../../cases.md#at-03) · [FT-05](../../cases.md#ft-05) · [DD-03](../../../detail/curation.md) · [接口](../../../../api/reference/04-curation.md) · [集成测试](../../../../backend/tests/curation/test_featured_lists.py)

## 复现

在仓库根目录按照[后端测试说明](../../../../backend/README.md)配置依赖和 `TEST_DATABASE_URL`，使用库名以 `_test` 结尾的独立 PostgreSQL 18 数据库。每例单独创建并清理 schema。[固定样本](../../../../backend/samples/fixtures/i2/seed.sql)的 T 为 `2026-12-30T00:00:00Z`，上海时间 08:00。下表记录 FastAPI TestClient 的 HTTP 响应和同一测试库中的查询结果。路径省略 `/api/v1`，每名成员独立登录，写请求携带同源会话、防伪令牌和幂等键。

```sh
python -m pytest -q backend/tests/curation/test_featured_lists.py
python -m pytest -q backend/tests/curation backend/tests/reading
```

## 首榜和展示历史

管理员分别提名、批准帖 1 和 2，并批准预置候选 4。帖 3 有 3 张正评，原批准在 T−48 小时，最近一次恢复在 T−2 小时。帖 1 有 2 张正评，帖 2、4 均为 0 张。帖 5 缺少原批准记录，普通阅读保留，生成新榜时不选入。使用 [publish_list](../../../../backend/app/featured_lists.py) 注入时钟，部署时使用[同一发布入口的命令](../../../../backend/README.md#发布精选榜单)。

| 发布键及操作 | featured_lists 的上海日期 / is_first | placements 按 position 排列 | GET /posts?entry=featured&sort=rank |
| --- | --- | --- | --- |
| 尚未发布 | 无 | 无 | 空 |
| T，`first` | 12 月 30 日 / true | 1 探索，3、4、2 常规 | 1、3、4、2 |
| 帖 2 的 updated_at 增加一小时，`second` | 12 月 30 日 / false | 3、1、2、4 常规 | 3、1、2、4 |
| 用 `first` 重试并将容量改为 1 | 返回第一版编号，不新增榜单 | 第一版仍有原来的 4 行 | 3、1、2、4 |
| T+16 小时，`third` | 12 月 31 日 / true | 3、1、2、4 常规 | 3、1、2、4 |

三次发布共 12 个位置。两类位置都计入已展示，重放、读取和降权均不改写历史。探索窗口取 `(发布时间 − 24 小时, 发布时间]`，单独推进到恰好 24 小时时，帖 2 只进常规位。并发验证使用容量 1，故意阻止探索位插入时整次发布回滚。解除故障后，以两个不同键并发发起三次发布，仅生成一份首榜和一份常规榜。另一次测试在发布阻塞于帖 1 的行锁时隐藏该帖，帖 2 获得唯一探索位。

## 两账号对照

帖 1 的两票分别在 T−180 秒与 T−90 秒。受限成员评价只得 `personal`，reader3 投有效正评并重试后共 3 票。甲为 reader1，乙为 reader2。分别在批准前和发布后设置过滤，两组均验证甲看不到精选帖 1、乙和游客仍可见。

| 操作 | 甲的响应 | 乙的响应或数据库结果 |
| --- | --- | --- |
| 发布后读精选，page=1、limit=1 | 帖 1，total=2 | 乙用甲的游标返回 422 |
| 甲 `PUT /me/filters/1`，重试并换键再提交 | 200，`{"accepted":true}` | personal_filters 仅 1 行，member_id=3、post_id=1 |
| 两人均关注作者 9 | 精选和关注均只见帖 3，精选 total=1 | 乙精选和关注均含 1、3 |
| `GET /posts/1` 和普通检索 | 可读，myFilter=true，3 票 | 可读，myFilter=false，3 票 |
| 甲 `DELETE /me/filters/1`，再重放旧 PUT | 204 无响应体，精选恢复 1、3 | 旧请求不会重新写入偏好 |

换榜后旧精选游标返回 422。若撤销过滤时该帖已被降权，推荐仍为空。

## 三票撤榜及复核

单独从原始样本发布帖 3，在该帖添加讨论。受限成员投低评后，moderator、boundary、admin 依次 `PUT /posts/3/vote`，请求体为 `{"direction":"negative"}`。前两张有效低评后精选仍有帖 3。第三张生效时正负各 3 票，精选 `items=[]`、`total=0`。最新列表、原帖和 `GET /posts/3/comments` 仍可读。

`GET /feature-candidates?state=downranked` 返回一项。最新 `featured_decisions` 为自动 `downrank`，operator_id 为空、approval_id=1。低评同键重试或换键重复提交，均只新增一次降权和一条降权审计。历史位置仍为帖 3 的常规位。

每组独立重建上述状态，由 admin 向 `POST /posts/3/feature-decisions` 提交下表动作和理由“复核内部备注”。用返回的 decisionId 核对数据库。三组均由 operator_id=1 写入对应动作及内部理由，待复核队列清空，原讨论保留，无重复入选通知。

| action | HTTP 200 的 featureState | 新决定的 approval_id | 当前榜与公开详情 |
| --- | --- | --- | --- |
| restore_featured | featured | 1 | 原帖 3 回到原位，沿用原批准理由“步骤完整，实验可复现。”及 T−48 小时的入选时间 |
| restore_normal | normal | NULL | 不在精选，无公开入选理由 |
| maintain_downrank | downranked | NULL | 维持降权，无公开入选理由 |

非管理员返回 403，空白理由返回 422。相同请求重放取得同一决定，新键重复裁定返回 409。两名管理员并发裁定时一人得到 200，另一人得到 409，只新增一次人工裁定及审计。阻止降权审计写入时第三票返回 503，票数、精选状态、决定和回执一起回滚，恢复后可同键重试。

版务隐藏优先于等待锁的恢复请求和旧请求重放，均返回 404。版务恢复后帖子为常规，旧回执不重新执行。常规帖再次降权时无法引用历史上已失效的批准。另行重新提名并获批的帖子须等新榜发布才可展示。

## 同一时刻重新批准

在固定时钟 T 发布帖 3，执行版务隐藏和恢复，再次提名、批准同一原帖。分别让重新批准发生在 T 和 T+60 秒。两组在下次发布前均返回 `items=[]`、`total=0`。下一次发布后可见帖 3。按榜单编号查询 `placements.approval_id`，旧位置仍指向原批准 1，新位置指向本次返回的决定编号。降权复核的“恢复精选”继续沿用原批准，原位置仍可用。

运行 `python -m pytest -q backend/tests/db/test_i1_db.py` 校验[迁移](../../../../backend/migrations/versions/0005_i2_placement_approval.py)与空库建表结构一致，并验证升级、回退与再次升级保留已有位置，禁止把其他帖子的决定关联到该位置。没有批准编号的历史位置仍可按旧数据读取，缺少决定日志或有明确早于发布时间的有效批准时可展示。

上述验证覆盖后端和数据库。页面控件及浏览器联调由 #149、#150、#154 跟进。
