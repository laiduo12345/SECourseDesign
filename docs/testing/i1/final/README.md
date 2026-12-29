# I1 最终验收 · 基础社区与投稿

[迭代计划](../../../iterations.md) · [用例库](../../cases.md) · [故事追溯](../../story-acceptance.md) · [交付范围](../../../../CHANGELOG.md)

2026-12-29 复验 [`e1ade73`](https://github.com/laiduo12345/SECourseDesign/commit/e1ade739028741b57d0a5f12024ae193ce54817f)。应用取自该提交，验收工具见[浏览器复验提交](https://github.com/laiduo12345/SECourseDesign/commit/3bf509b1724c9fc44e31eefd0e4ce64c44b8db43)。[I1 里程碑](https://github.com/laiduo12345/SECourseDesign/milestone/1)中的 7 条故事和 21 项任务均已关闭。阶段验收覆盖下表列出的分支，发布仍需其他成员评审、批准并核对发布 PR 的 CI。

## 用户流程

| 故事与用例 | 本次观察 | 可核对的证据 |
| --- | --- | --- |
| [#5 注册与退出](../../story-acceptance.md#us-01) · AT-06 | 重复注册返回 409，游客发布返回 401。退出后旧会话重放和另发完整私稿均返回 401。 | [双账号记录](browser/results.json) |
| [#6 草稿与发布](../../story-acceptance.md#us-02) · FT-02、IT-01 | 重启前后稿件编号、版本和内容摘要一致。缺板块返回 422。发布响应丢失后同键重试只增加 1 篇帖子、1 条流水和 1 张回执。 | [重试提示](browser/1280-response-lost.png) · [最终原帖](browser/1280-reader-detail.png) |
| [#7 外链推荐](../../story-acceptance.md#us-03) · AT-10、FT-10、AT-07 成员分支 | 带跟踪参数的地址和版本别名均关联同一原帖。关联、通过、退回各执行一次，仅通过新增公开帖。退回后推荐人可编辑原稿。 | [复核结果](browser/review.png) · [并发与回滚](../../../../backend/tests/intake/test_transactions.py) · [种子与复核](../../../../backend/tests/intake/test_seed_review.py) |
| [#8 私稿隔离](../../story-acceptance.md#us-04) · FT-02 | 另一成员按编号读、写及访问公开直链均返回 404。按关键词检索，发布前 0 条，发布后按关键词和标签找到 1 条。 | [发布前](browser/360-reader-private.png) · [发布后](browser/360-reader-search.png) |
| [#9 组合筛选](../../story-acceptance.md#us-05) · FT-11 | 两档宽度下前两页 20 个编号互异，从详情返回恢复第 2 页和原链接焦点。搜索「性能」回到第 1 页，共 29 条。 | [浏览器与演示数据](browser/scenarios.json) · [可见性及翻页](../../../../backend/tests/reading/test_reading.py) |
| [#10 并发检索](../../story-acceptance.md#us-06) · QT-01 | 最新列表和组合检索分别验证页码、内容顺序和可见总数。 | [两组压测](#qt-01) |
| [#21 答案采纳](../../story-acceptance.md#us-17) · FT-03 | 提问者从答案 1 改选 3 再改选 2。另一成员代选返回 403。重放选择 3 的原请求返回原回执，刷新后仍只有 2 被采纳。 | [最终标记](browser/adoption.png) · [重放与竞争选择](../../../../backend/tests/community/test_adoption.py) |

双账号流程在 360 和 1280 像素下各从一个新卷启动，使用同一卷重启 PostgreSQL 并重建 API 和 Web。另一组浏览器场景使用独立演示库，初始化并核验 20 个账号、6 个板块、60 篇公开帖和 33 个标签。两套环境独立清理。浏览器为 Chromium 153 无头模式，窄屏为模拟视口。此次未做实体手机、跨内核或丢失数据卷后的备份恢复测试。

<a id="qt-01"></a>

## QT-01 检索性能

**`qt01-v1`**　1 万篇公开帖、1000 个账号、10 个板块。两组各用 20 个并发客户端，预热 60 秒，随后正式测量 300 秒。门槛为各组至少 500 次有效请求、P95 ≤ 2000 毫秒且 5xx 比例 < 1%。

| 第 1 页，每页 20 条 | 正式请求 | P95（毫秒） | 5xx | 超时 / 客户端失败 / 内容错误 | 结论 |
| --- | ---: | ---: | ---: | ---: | --- |
| [最新列表](qt01/latest.csv.gz) | 70,532 | 117.0909 | 0（0%） | 0 / 0 / 0 | 通过 |
| [组合检索](qt01/search.csv.gz) | 18,853 | 407.7345 | 0（0%） | 0 / 0 / 0 | 通过 |

[运行参数](qt01/run.json) · [汇总](qt01/summary.json) · [最新列表预热](qt01/latest-warmup.csv.gz) · [组合检索预热](qt01/search-warmup.csv.gz) · [压测脚本](../../../../backend/perf/load_test.py)

- 每次同时校验可读总数和 20 条记录的顺序。最新列表总数为 10000。组合检索取板块 4、问答类型、标签 PostgreSQL 和中文短词「索引」，总数为 167。对正式请求耗时升序取第 `ceil(0.95 × n)` 项，预热文件单列。
- 本机 Windows，Docker Desktop Linux 虚拟机 14 个逻辑处理器、15.37 GiB 内存。Python 3.13.7 客户端经本机 HTTPS 与 Nginx 访问单进程 Uvicorn（2 CPU、1 GiB），PostgreSQL 18.7 使用独立卷（3 CPU、2 GiB）。与其他本机容器共享宿主机，部分浏览器复验与压测重叠。
- 结果仅适用于本次样本、资源和首页请求。默认界面每页 10 条，此处沿用 20 条的压测规模。旧测没有页码参数，数据库版本与存储方式也有差异，不据此推断性能增幅。

## 回归检查

| 项目 | 实测结果 |
| --- | --- |
| 后端及契约 | Python 3.13.13，独立 PostgreSQL 18 测试库，[`backend/tests`](../../../../backend/tests/) 共 219 项通过。`backend/app` 语句覆盖 2222/2293（96.90%），分支覆盖 564/634（88.96%）。[分组统计](regression.json) |
| 前端及构建 | Node 24.18.0，20 个测试文件、101 项通过。重新生成 OpenAPI 类型后无差异，生产构建通过。 |
| 设计与接口 | 6 项架构决策、24 个用例、40 项测试设计、77 个接口操作、7 份手册及 88 个模式示例通过校验。 |
| 部署与数据库 | Compose 配置、会话与代理检查通过。两次空库建表均为 53 表、281 列。原文地址、投票、结案的提交和回滚共 6 组竞争写入通过。[数据库原始记录](db-check.txt) |

后端另覆盖[资料归属](../../../../backend/tests/identity/test_profile.py)、[作者修订与删除](../../../../backend/tests/community/test_management.py)、[并发发布和回滚](../../../../backend/tests/community/test_publication.py)及[相似度边界](../../../../backend/tests/dedup/test_dedup.py)。这些断言由自动化回归执行，和上表浏览器观察分列。

## 复现方法

在包含本次验收脚本的仓库根目录运行。使用 Git、Python 3.13、Docker Linux 容器和支持 `!override` 的 Compose。按[后端说明](../../../../backend/README.md#建立一次性本地环境)准备独立测试库并设置 `TEST_DATABASE_URL`。在激活的 Python 虚拟环境中执行以下命令。前端使用 Node 24。

```powershell
python -m pip install -r backend/requirements-dev.txt -r .github/requirements-ci.txt coverage==7.18.1
python -m deploy.check_compose
python -m coverage run --branch --source=backend/app -m pytest -q backend/tests
python -m coverage report -m
python docs/design/check_design.py
python docs/testing/check_cases.py
python api/verify.py
python -c "from db.verify import IMAGE; import subprocess; subprocess.run(['docker','pull',IMAGE],check=True)"
python db/verify.py
```

数据库独立检查需要[测试计划](../../README.md#持续集成)指定的固定镜像。前端在 `frontend` 目录依次执行 `npm ci`、`npm run types`、`git diff --exit-code -- src/api/schema.d.ts`、`npm test`、`npm run build`。

```powershell
python -m pip install playwright==1.64.1 cryptography==46.0.5
python -m playwright install chromium --only-shell
$ref = 'e1ade739028741b57d0a5f12024ae193ce54817f'
$out = "../i1-final-$(Get-Date -Format yyyyMMdd-HHmmss)"
python -m deploy.i1_demo --ref $ref --out "$out/empty"
if ($LASTEXITCODE) { throw "双账号复验失败" }
python -m deploy.i1_scenarios --ref $ref --out "$out/demo"
if ($LASTEXITCODE) { throw "演示场景复验失败" }
python -m backend.perf.load_test --recompute docs/testing/i1/final/qt01
```

已有 Chromium 可把 `I1_CHROMIUM` 设为其可执行文件的完整路径。两条浏览器命令各自从 Git 归档构建，使用随机本机端口、独立网络、数据卷和临时口令。检查两个 JSON 中的应用提交、`passed` 和 `cleanup`。压测全量重跑见 [QT-01 操作说明](../../../../backend/perf/README.md#从空库重跑)，记录实际部署提交和资源限制，另建结果目录。

## 复验中处理的问题

- 本机默认浏览器构建缺失，改用已有 Chromium。双账号脚本曾同时选中标题输入和离开确认框标题，限定为表单控件后从空库重跑，两档宽度均通过。
- 翻页脚本最初在路由切换时选中列表中的文章类型标签，改为等待详情正文标题。重新初始化演示库后完成翻页、改选和复核。
- [#120](https://github.com/laiduo12345/SECourseDesign/pull/120) 增加页码与可见总数。原压测未传页码，本次明确传入页码、条数并校验总数，保留[旧报告](../../qt01/summary.json)。

本次使用 Codex 辅助编写脚本、执行测试、复算与整理证据。人工评审、处理意见与发布决定以对应 PR 的实际记录为准。
