# I2-K04　投票事务与本人选择回读

[执行单 #139](https://github.com/laiduo12345/SECourseDesign/issues/139) · [FR-11 / UC-11](../../../srs.md) · [DD-03](../../../detail/curation.md) · [AT-03 计票部分](../../cases.md#at-03) · [初始实现与测试 eab14c3](https://github.com/laiduo12345/SECourseDesign/commit/eab14c3dba15fb4721c524246727962038ea72aa)

## 接口与交接

[评价接口](../../../../api/reference/04-curation.md#op-vote)使用当前会话。请求 `PUT /api/v1/posts/{postId}/vote` 时携带来源、防伪令牌和请求键，`direction` 可填 `positive`、`negative` 或 `withdraw`。同一次动作重试沿用原键。旧键会返回历史回执，刷新时应读 `GET /api/v1/posts/{postId}` 获取最新选择。

- [#146 评价组件](https://github.com/laiduo12345/SECourseDesign/issues/146) 可对照 [K01 样例](../../../../api/examples/i2/votes.json)。从 `myVote.direction` 读取选中项，未投或撤回后省略 `myVote`。`personal` 只表示本人选择。显示计数时读取 `summary.positiveVotes` 和 `summary.negativeVotes`。
- [#142 候选](https://github.com/laiduo12345/SECourseDesign/issues/142) 与 [#143 降权](https://github.com/laiduo12345/SECourseDesign/issues/143) 可在 [应用工厂](../../../../backend/app/factory.py) 注入 `VoteHooks(reconcile=...)`。有效票变化后，[投票服务](../../../../backend/app/curation.py) 在同帖行锁内调用 `reconcile(db, post, totals)`。通过 `totals.positive` 和 `totals.negative` 读取更新后的总数，沿用传入连接写入，提交和回滚由外层统一处理。纯个人票变化和重试不触发回调。
- #139 的原始验证仅覆盖计票。后续 [#142 验证记录](../142/README.md) 接入了默认候选逻辑，显式注入的 `reconcile` 回调仍可独立验证计票。低评降权和浏览器联调另验。集中投票按 FR-19 留在 I3，59 秒内第三票待复核的 [Story #17](https://github.com/laiduo12345/SECourseDesign/issues/17) 保持开放。

## 复验方法

在仓库根目录按[后端说明](../../../../backend/README.md)安装开发依赖，配置指向专用 PostgreSQL 18 测试库的 `TEST_DATABASE_URL`，库名须以 `_test` 结尾。[专项测试](../../../../backend/tests/curation/test_votes.py)为每项用例创建随机模式，装载 [K01 数据](../../../../backend/samples/fixtures/i2/seed.sql)，通过 FastAPI TestClient 和真实数据库读写。无需复位共享演示库。

```sh
python -m pytest -q backend/tests/curation
python -m pip install coverage==7.18.1
python -m coverage run --branch --source=backend/app -m pytest -q backend/tests
python -m coverage report -m backend/app/curation.py backend/app/reading/service.py backend/app/factory.py
```

本地环境为 Windows 11、Python 3.13.7、PostgreSQL 18.7（UTC）。四会话并发用例使用数据库时间，其余投票用例注入 `FixtureClock().now`，起点 T 为 `2026-12-30T00:00:00Z`。普通服务获取行锁后读取数据库时间。

| 检查 | 实测结果 |
| --- | --- |
| K01 样例与读取隔离 | 2 号帖由 reader1 正评、改低评、撤回，有效票从 1/0 到 0/1，再回 0/0。reader2、游客及已撤销会话读不到他人选择，列表只返回汇总。 |
| 请求重放 | 同向换键保留提交号和受理时间。改投后重放旧键只返回旧回执，同键换内容返回 409。撤回原票返回 inactive，空票新键撤回返回 none。 |
| 资格与处置 | 距注册满七天还差一秒的账号、限流中的账号只留个人选择。刚满 168 小时可计票。公开贡献已有三张有效正评时记录 trusted。禁言、封禁返回 403。不可见目标返回 404。 |
| 改投时的信誉快照 | 2 号帖作者 reader1 投出第三张正评，此时给 5 号帖投票记录为 `trusted`。作者把 2 号帖的正评改成低评后，该帖只剩两张正评。修复前新低评仍记为 `trusted`，按 DD-03 先关闭旧票再判级后，新低评记为 `regular`，5 号帖的原快照不变。 |
| AT-03 普通三票 | 1 号帖前两票在 T−180 秒和 T−90 秒。限流账号评价后仍为 2，reader3 评价后为 3，重复请求后仍为 3。仅向回调传递一次 3/0，帖子未自动加精。 |
| 锁后重查与并发 | 等锁期间跨过七天边界的请求按锁后时间计票。等锁期间退出则返回 401，未写票和回执。四个并发会话含同人重放、改向和另一人投票，共三次提交、两份当前选择，详情和明细一致。 |
| NFR-04 回滚 | 在回执插入后用数据库触发器注入异常，接口返回 503。原票仍有效，新票、测试回调写入的候选及新回执均回滚。撤掉故障后复用原键只提交一次。 |

## 自动化结果

专项 12 项、全后端 271 项均通过。Coverage.py 7.18.1 按全后端测试统计以下三个应用文件，采用工具默认排除规则。

| 文件 | 已执行语句 / 总语句 | 已覆盖分支 / 总分支 | 未覆盖路径 |
| --- | ---: | ---: | --- |
| `backend/app/curation.py` | 71/72 | 17/18 | 同一请求锁后复查时，会话仍有效却变成另一成员的保护分支 |
| `backend/app/reading/service.py` | 104/108 | 41/46 | 现有排名游标、无时区时间和资料库按更新时间排序的分支 |
| `backend/app/factory.py` | 45/45 | 0/0 | 无 |

Codex 辅助实现、测试与记录。人工评审和跨任务验收结论以团队实际记录为准。
