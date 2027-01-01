# 测试计划

[用例库](cases.md) · [测试报告与故事追溯](story-acceptance.md) · [I1 最终验收](i1/final/README.md) · [需求基线](../srs.md) · [设计矩阵](../design/traceability.md)

用例库定义操作与预期，测试报告记录受测版本、实际结果和限制。验收步骤由客户视角的成员编写或复核，标准变更须保留理由和确认依据。

I2 的 [DEP-T3 部署、停采和回退记录](i2/145/README.md)包含受测镜像、运行链接、独立恢复方法和线上复核清单。

## 测试职责

- 作者运行单元测试和 CI，记录核心模块覆盖率。联调时由接口两侧的成员结对，轮间交换复核对象。
- 测试负责人按[迭代范围](../iterations.md)汇总验收、功能、集成及非功能结果。I1 使用[双账号空库演示](i1/72/README.md)核对私稿隔离、重启恢复、发布重试、组合检索和退出失效。外链、问答和压测分别验证。
- 发布负责人核对测试报告、缺陷复测和人工批准。按[协作规范](../project-operation-rules.md)记录放行依据。

## 单元、集成与系统测试

| 单元与操作 | 代表输入 | 判定方法 |
| --- | --- | --- |
| DD-01 · QuotaPolicy.check | 新号最近三次成功在 10:00、10:01、10:02。分别在 10:03 和 10:10 检查 | 先返回 10:10 可重试，后一次允许。失败和保存不计入 |
| DD-01 · ReceiptStore.find | 同账号同操作同目标同键，分别重复相同输入和更换内容 | 前者返回原结果引用，后者冲突，另一账号不能读取该结果 |
| DD-02 · URLPolicy.normalize | `https://EXAMPLE.org/X?k=7&utm_source=t#p` | 得到 `https://example.org/X?k=7`，再规范化结果不变 |
| DD-02 · Similarity.compare | ABCDE 对 ABCDEF、ABCDEFG。另测空串、单字符与重复片段 | 4/5 送审，4/6 不命中。空串不匹配，完全相同的非空单字符匹配，片段去重 |
| DD-03 · VoteWindow.members | 正向第 0、20 秒已有两人，第三人分别在第 59、60 秒提交。混入反向、撤回和待审票 | 两组独立执行。前者待审、后者生效，反向和撤回不计，同向有效与待审计入人数 |
| DD-03 · FeaturePolicy.reconcile | 正负票同时达到 3，复核前重试 | 先降权，禁止重复撤榜与重复通知 |

单元测试使用可注入时钟和仓储替身。集成测试连接独立 PostgreSQL，使用两个真实会话观察阻塞、提交和回滚。HTTP 测试核对状态码、响应模型、权限、回执及数据库副作用。系统测试使用浏览器从登录开始，分别观察作者、另一成员和管理员的界面与记录。验收人员按 AT 中的用户目标判断结果，不能只检查 HTTP 成功码。

[覆盖率报告](story-acceptance.md#后端覆盖率)按模块记录语句与分支覆盖的分子、分母、排除规则和未覆盖路径。重点复核授权失败、重复动作、时间边界和异常回滚。

## 可复验的环境

[I2 公共契约与隔离样本](i2/130/README.md)列出来源、审核、评价和精选场景，包含两轮复位、数据清单与 #17 的验收边界。

- 记录提交号、样本版本、CPU、内存、操作系统、浏览器版号及容器镜像。使用合成账号和自建订阅样本，日志移除令牌、密码和私有正文。每个分支从相同初态恢复，避免前一组留下的计数影响下一组。
- 准备游客、新号、刚满七天的账号、高信誉账号、限流及禁言账号、两个板块的版主和管理员。每个投票实验至少三名独立合资格成员。固定数据库时钟或注入明确的受理时刻，记录时区。
- QT-01 固定 1 万条公开内容、1000 账号和 10 板块。最新列表与组合检索分别用 20 并发，预热 1 分钟后持续 5 分钟，各至少 500 次。保留请求时间、响应状态和耗时。分别对耗时升序取第 `ceil(0.95 × n)` 项，分别计算 5xx 占请求数比例。另记超时、客户端失败和命中条数，不得过滤慢请求。P95 ≤ 2 秒且服务端错误率 < 1% 才通过。记录中文短词样本，外部采集和关注流单列。
- QT-05 同版桌面浏览器使用 1280 与 360 CSS 像素视口。QT-06 对每次独立动作记录事件编号、提交时刻、刷新后首次可见时刻，用同一时间源计算差值。不得用平均时间替代逐条 10 秒上限。

## 持续集成

[设计和数据库工作流](../../.github/workflows/verify.yml)检查模型、契约、用例映射及 PostgreSQL 约束。[应用工作流](../../.github/workflows/i1.yml)检查部署配置，运行前后端测试并构建应用和镜像。两项工作流均在推送和目标为 `dev`、`main` 的 PR 上运行。每次发布前核对 PR 上的 `application`、`design`、`postgres` 三个作业，按提交查看 [Actions 运行记录](https://github.com/laiduo12345/SECourseDesign/actions)。

在仓库根目录使用 Python 3.13 虚拟环境和 Docker 复查设计与数据库。接口手册不一致时，核对契约后用 `python api/generate_reference.py` 重新生成。

```sh
python -m pip install -r .github/requirements-ci.txt
python docs/design/check_design.py
python docs/testing/check_cases.py
python api/verify.py
python -c "from db.verify import IMAGE; import subprocess; subprocess.run(['docker', 'pull', IMAGE], check=True)"
python db/verify.py
```

应用测试见[后端](../../backend/README.md)、[前端](../../frontend/README.md)及[部署说明](../../deploy/README.md)。浏览器演示与[正式压测](../../backend/perf/README.md)单独执行，静态检查不计入业务验收。

## 结果与缺陷

按用例和分支记录受测提交、初态、实测结果、限制与脱敏证据。执行者和时间由原始记录保留。区分未覆盖、失败和不适用的可选扩展。保留首次失败、缺陷 Issue、修复提交及相同样本复测结果。越权、数据丢失、重放多写或核心流程不可用时暂停放行。
