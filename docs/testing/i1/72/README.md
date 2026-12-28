# DevForum 首演候选验收 · v0.1.0-alpha.1

**[#72](https://github.com/laiduo12345/SECourseDesign/issues/72) 的 5 项验收条件均已通过。** 本机在 360 和 1280 像素宽度下分别从空库运行，重建后均读回同一份私稿，发布重试后均只新增一篇帖子。本页记录首演候选版本，未创建标签。

[结果与环境明细](evidence/results.json) · [本机复现命令](rerun.md) · [环境脚本](../../../../deploy/i1_demo.py) · [浏览器脚本](../../../../deploy/i1_browser.py)

## 测试范围

| 项目 | 本机记录 |
| --- | --- |
| 应用提交 | [`7a99e34dffbb3a0168443a453f106e8ecf3ec7cf`](https://github.com/laiduo12345/SECourseDesign/commit/7a99e34dffbb3a0168443a453f106e8ecf3ec7cf)，从 Git 归档构建。执行脚本来自本地测试分支，脚本内容摘要单列在结果文件中 |
| 正式记录 | 2026-12-28 21:45:49 至 21:47:09（北京时间），Windows、Docker Engine 29.9.2、Compose 5.6.1 |
| 浏览器 | Chromium 153.0.8010.12，无头模式，360 × 900 和 1280 × 900。Python 3.13.7、Playwright 1.64.1、cryptography 46.0.5 |
| 数据 | PostgreSQL 18.7，样本 `i1-db-sample-2026.12-v1`。每轮新建空卷，分别验证装载前成员、帖子、板块计数均为 0，装载后样本自检通过 |
| 运行镜像 ID 前 12 位 | Web `908bec9c5f35`、API `7353f118ed54`、数据库 `6ffe8a1f493d`。完整 ID 见结果文件各轮 `persistence` |
| 候选提交的 CI | [I1 application](https://github.com/laiduo12345/SECourseDesign/actions/runs/52303123209) 与 [DevForum verification](https://github.com/laiduo12345/SECourseDesign/actions/runs/52303123392) 均成功。本地新增的浏览器脚本单独执行 |

## 演示步骤和实测结果

甲为作者，乙为读者，两人各自注册并登录，游客使用第三个浏览器上下文。两轮均使用真实 Nginx、FastAPI、PostgreSQL 和编译后的前端。下表所有结果在两个宽度下均通过。

| 步骤 | 实测结果 | 360 像素 | 1280 像素 |
| --- | --- | --- | --- |
| 1. 注册并保存半稿 | 样本有 7 个账号。甲注册后为 8，重复注册返回 409 且仍为 8，乙注册后为 9。甲保存标题、标签和 Python 代码块，不填板块。游客发布返回 401 | [甲保存](evidence/360-author-saved.png) | [甲保存](evidence/1280-author-saved.png) |
| 2. 乙按编号读取、改写并检索 | 草稿读取、替换和公开直链均返回 404。编辑页无私稿内容，关键词命中 0 条，甲回读原稿不变 | [乙检索](evidence/360-reader-private.png) | [乙检索](evidence/1280-reader-private.png) |
| 3. 甲退出，重启数据库并重建应用 | PostgreSQL 进程重启，API 和 Web 由相同镜像创建新容器。甲重登后从草稿箱打开原稿，完整 API 响应与重建前相等 | [甲重登](evidence/360-author-restored.png) | [甲重登](evidence/1280-author-restored.png) |
| 4. 不填板块尝试发布 | 焦点移到板块，并显示“请选择板块”。接口独立验证返回 422，稿件版本、内容和公开帖数不变 | [缺项](evidence/360-missing-board.png) | [缺项](evidence/1280-missing-board.png) |
| 5. 续写、补齐并重试 | 正文续写后从版本 1 更新到 2。后端完成发布并返回 200 后，脚本丢弃首次响应。页面重试沿用原键和版本，同样返回 200，发布流水和成功回执各只增加 1 条 | [响应丢失](evidence/360-response-lost.png) | [响应丢失](evidence/1280-response-lost.png) |
| 6. 乙按关键词和标签查找 | 仅命中 1 篇，打开 `/posts/9`。逐字核对最终 Markdown 和代码块缩进、换行 | [检索](evidence/360-reader-search.png) · [原帖](evidence/360-reader-detail.png) | [检索](evidence/1280-reader-search.png) · [原帖](evidence/1280-reader-detail.png) |
| 7. 甲退出后重放 | 退出前旧会话可读取另一份完整私稿。退出后重放原发布请求和尝试发布该私稿均返回 401。公开帖数从发布前的 5 变为 6，重放后仍为 6，另一稿仍私有 | [结果](evidence/results.json) | [结果](evidence/results.json) |

## 持久化前后对照

两轮数据库独立，使用不同关键词。每个新库的首份测试稿均为 9 号，发布时沿用稿号。下表内容摘要为完整草稿字段按键排序后计算的 SHA-256 前 12 位，完整值见 JSON。

| 视口 | 关键词及标签 | 版本与状态 | 重建前摘要 | 重建后摘要 |
| --- | --- | --- | --- | --- |
| 360 | `trace34276306` · `log34276306` | 1，私稿 | `3f25aa54b38a` | `3f25aa54b38a` |
| 1280 | `tracede04bb71` · `logde04bb71` | 1，私稿 | `67cd999bc0d6` | `67cd999bc0d6` |

| 视口 | PostgreSQL 启动时间变化（UTC） | API 容器变化 | Web 容器变化 |
| --- | --- | --- | --- |
| 360 | 13:45:57 → 13:46:12 | `f7c1d08babc1` → `d4a4a47ae80d` | `6c2106dea817` → `a79dcbe341b0` |
| 1280 | 13:46:33 → 13:46:49 | `691e0f2e88c5` → `e58367ee4825` | `58faec44d030` → `8878a79c4ef2` |

## 复测结果与验收范围

| 分类 | 结论 |
| --- | --- |
| 失败与复测 | 预检发现 Playwright 默认浏览器版本未安装。使用 `I1_CHROMIUM` 指向本机已有的 Chromium 153 后，调试轮和正式轮均通过两种宽度。没有发现应用验收失败。正式结果仅采用本页链接的第二轮证据 |
| 阻塞项 | 无。两种宽度均完成全部步骤，测试卷已清理 |
| 未测项 | 未进行实体手机或不同浏览器内核的测试。本次只复跑首演所需的账号、私稿、发布、检索和恢复路径 |
| 已知限制 | 浏览器使用模拟视口，测试上下文信任临时自签证书。首次响应在后端提交后由浏览器测试工具丢弃，未注入物理网络故障。重启保留同一数据卷，不覆盖数据卷丢失后的备份恢复 |
| 完整 I1 增量 | 外链、问答、压测等按各自 Issue 记录另行验收。首演通过的范围不包含完整 I1 的发布放行。候选版本与标签审批见[迭代计划](../../../iterations.md) |
