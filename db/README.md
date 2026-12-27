# DevForum 数据库设计与复测

[需求及验收判据](../docs/srs.md) · [初始化 DDL](schema.sql) · [约束用例](checks.sql) · [隔离运行器](verify.py)

适用于 PostgreSQL 18 的 I1～I3 空库基线，共 53 张表、281 个字段。身份、帖子、采集、治理和消息保存在同一数据库中。可选 AI 建议与周报留给扩展版本。DDL 使用单事务和显式外键，不包含删除旧对象、重置已有库或替换生产数据的步骤。

**已有库升级（#67、#74）。** 新库统一运行下面的 `alembic upgrade head`。在 #64 迁移基线接入前按旧基线建成的库，仍可按历史说明由迁移角色执行 [067_draft_version.sql](upgrades/067_draft_version.sql) 与 [074_post_version.sql](upgrades/074_post_version.sql)；新的基线迁移也会幂等补齐这两步并登记版本。升级会取得表锁，安排在无写入的时段执行，并先备份。

## 四个领域的约束边界

| 设计领域 | 表与字段 | 数据库保证 | 服务负责 |
| --- | --- | --- | --- |
| ER-01 社区与身份 | 22 表，100 列 | 登录名、会话摘要唯一。同帖父回复、同题采纳、一个当前答案 | 验证会话、管辖和对象归属，执行限流、草稿隐私与退出 |
| ER-02 外部内容 | 14 表，82 列 | 主地址与别名共享唯一空间，公开版本属于原文，一个原文至多一帖，一个已知地址至多一个待审项 | 规范化、语义规则、来源启停、首个主地址与版本一起创建、批次汇总 |
| ER-03 评价与精选 | 8 表，41 列 | 当前选择唯一、一票一个复核、每帖一个开放候选、每榜同帖唯一 | 资格判定、窗口次序、门槛、裁定权限与首榜探索 |
| ER-04 治理与知识 | 9 表，58 列 | 目标二选一、决定与案件目标一致、首次结案唯一、专题去重、事件与收件人唯一 | 恢复前置状态、审计追加、通知接收者、可见性复验 |

## 规范化与访问

1. 标签、角色、订阅、目录位置各自成表，按语义存原子值。采集条目、投稿与审计使用 JSONB 保存不可变输入或时点证据。权限、关系、查重、状态和统计使用结构化字段。
2. 组合主键的非键属性依赖完整组合。答案正文取决于题号和答案序号，专题位置取决于专题与帖子，已读时间取决于事件和收件人。
3. 作者昵称、来源配置、板块名不复制进当前帖子或专题。版本标题取决于资源与版本号。用户输入、当时的投票资格、首次处理结果与当前结果具有不同时间语义。资格变化不得重写当时证据。
4. 以第三范式为目标。需要特别核对的冗余包括采纳回执中保存的目标和采纳记录号、关联案件的处置目标、当前推荐状态与决定历史。保留目标用于重放核验和直接版务，组合外键阻止引用错题或错对象。推荐状态是服务维护的当前投影，与决定、撤榜和审计在同一事务更新。不能靠索引替代跨状态校验。
5. 首次部署由迁移角色创建表。应用按最小权限授予必要表读写和序列使用权，审计仅追加与授权查询，业务账号不得改写审计。脚本不创建部署账号或凭据。身份与板块授权在应用层复验。

## 事务与查询

- 所有写路径先验证主体和请求绑定。锁顺序在同一用例中保持一致。按人限制配额时先锁账号，再锁相关帖子。同帖选票只在持锁后登记受理时间。批操作按主键排序，死锁或序列化失败时回滚整个用例并以原请求键重试。
- 外部输入先按规范地址竞争唯一行，冲突后重新读取获胜记录。相似度跨地址比较时由所有原文创建路径共用事务级互斥区，再比较最新已提交条目，最后写版本与回执。该区内不访问网络。首版以写入吞吐换取确定的比较结果。
- 最新列表与板块索引只保留公开行。组合检索经标签反向索引与权限条件，使用稳定排序和游标。只统计仍生效的当前票。知识库按原帖重查，收件箱按接收人和时间取页。
- 主键采用身份列或业务组合键，外键默认限制删除。删除帖子使用状态终结，保留原文占用和审计。时间使用带时区时间戳，业务日按 Asia/Shanghai 计算。

## 在隔离环境复测

Python 3.10 以上和可用的 Docker Linux 引擎即可，运行器只使用标准库。首次缺少镜像时先执行第一行。第二行从仓库根目录执行。

```sh
docker pull postgres@sha256:3a82e1f56c8f0f5616a11103ac3d47e632c3938698946a7ad26da0df1334744a
python db/verify.py
```

脚本只启动随机命名的临时容器。网络隔离，不映射端口，不挂载仓库或现有数据库，数据存在内存文件系统。通过容器内的 psql 在两个新空库各执行一次完整脚本，比较字段、约束与索引目录，再分别运行正反例。测试数据依赖空库分配的主键顺序，禁止在业务库单独执行 checks.sql。

## 开发库、迁移基线与 I1 样本

基线 DDL 仍以 [schema.sql](schema.sql) 为准；Alembic 的 [基线迁移](../backend/migrations/versions/0001_i1_baseline.py) 使用其冻结副本 [0001_i1_baseline.sql](../backend/migrations/sql/0001_i1_baseline.sql)。配置入口是 [alembic.ini](../backend/alembic.ini)，[环境变量样例](../.env.example)分别列出迁移连接和应用连接。**开发库**（`devforum`）与**测试库**（`devforum_test`）使用不同角色和连接，互不复用。

| 连接 | 用途 | 约束 |
| --- | --- | --- |
| `MIGRATION_DATABASE_URL` | Alembic 建表和后续升级 | 初始化管理员/迁移角色；首次空库需要 `CREATEROLE`，用于按 `DATABASE_URL` 幂等创建受限应用角色 |
| `DATABASE_URL` | 应用、种子脚本、测试 | 受限角色 `app`；只有 DML 和序列使用权限，`audit_logs` 只能追加和查询 |
| `TEST_DATABASE_URL` | 仅 pytest | 数据库名以 `_test` 结尾；测试在随机 schema 中运行，结束后删除该 schema |

在仓库根目录激活 `backend/.venv` 后，首次初始化开发库：

```powershell
$env:MIGRATION_DATABASE_URL = 'postgresql+psycopg://postgres:<编码后的密码>@127.0.0.1:5432/devforum'
$env:DATABASE_URL = 'postgresql+psycopg://app:<编码后的密码>@127.0.0.1:5432/devforum'
python -m alembic -c backend/alembic.ini upgrade head
python -m backend.samples.i1
python -m backend.samples.i1 --verify
```

在 `backend/` 目录或容器内（工作目录 `/srv/backend`）运行时可省略 `-c backend/alembic.ini`，并把模块名换成 `samples.i1`。`upgrade head` 在空库建立 53 张基线表、281 个字段和 `member/moderator/admin` 三个角色，并按两个连接的环境变量创建/更新应用角色。**只在迁移成功后写入样本**；种子脚本不建表、不创建角色。

- **已有库升级**：先备份，再运行同一 `upgrade head`。若库是由旧 `schema.sql` 建立且尚无 `alembic_version`，基线迁移会幂等补齐 #67/#74 的 `draft_version`、`ix_author_drafts`、`post_version`，核对 53 张表/281 个字段后只登记版本，不重建或清空数据；字段数量仍不符或库不完整会直接报错，此时不要手工 stamp，应按实际版本升级或改用隔离测试库。已登记版本的库由 Alembic 正常增量升级。
- **重复启动**：再次运行 `upgrade head` 不会再执行已登记的基线；再次运行样本命令按登录名、板块名、标签名、作者/类型/标题和规范 URL 更新同一批行，不新增重复账号或帖子。样本账号的角色、版主授权、时间字段会被重置为下表状态。
- **隔离测试库重建**：只创建/删除 `TEST_DATABASE_URL` 指向库内的随机 schema；不要对该连接运行种子。新增迁移测试见 [test_i1_db.py](../backend/tests/db/test_i1_db.py)，分别覆盖空 schema 迁移、旧 schema 接管和样本重放。重建测试库不会连接开发库。
- **重启保留数据**：Compose 的 `db` 使用命名卷 `pgdata`，`docker compose restart db` 或 `down` 后再 `up`（不加 `-v`）都复用原卷；本地实例重启时复用同一数据目录。不要删除卷或重建开发库来验证重启。写入一份草稿后，重启前后用同一 `id`、`title`、`body_markdown`、`draft_version` 查询即可对照。

### 样本 `i1-db-sample-2026.12-v1`

样本由 [backend/samples/i1.py](../backend/samples/i1.py) 生成，全部为合成数据。演示口令（仅本地开发，不是任何真实凭据）为 `DevForum-Demo-Only-2026!`；可用 `DEVFORUM_SEED_PASSWORD` 覆盖，但覆盖后需用同一值重跑才能登录。注册时间相对执行时刻计算。

| 登录名 | 角色/状态 | 注册时间 | 样本用途 |
| --- | --- | --- | --- |
| `jia` | `member` | 30 天前 | 甲：公开文章、外部原文、私有文章草稿、外链私稿 |
| `yi` | `member` | 27 天前 | 乙：公开讨论、公开问题、私有文章草稿 |
| `newbie` | `member`，无处置 | 12 小时前 | 新号：未满 7×24 小时 |
| `qualified` | `member`，无处置 | 7×24 小时 + 1 小时 | 刚满 7 天的合资格账号（未构造高信誉提名门槛） |
| `restricted` | `member`，生效 `throttle` | 60 天前 | 受限账号：限流至执行时刻后 2 天 |
| `moderator` | `member` + `moderator`，仅授权“数据库” | 60 天前 | 版主：不能处置“后端工程” |
| `admin` | `member` + `admin` | 90 天前 | 管理员：全站处置 |

板块为“数据库”和“后端工程”；标签为 `PostgreSQL`、`FastAPI`、`索引`。公开帖包括 `样本：甲公开复盘（PostgreSQL 索引）`、`样本：乙公开讨论（FastAPI 依赖注入）`、`样本：乙公开提问（迁移后序列权限）`、`样本：合资格账号的公开复盘` 和 `样本：外链原文（主地址与别名）`。私稿包括 `样本：甲的私有草稿（PostgreSQL 索引）`、`样本：乙的私有草稿（FastAPI 事务）` 和 `样本：甲的外链草稿（未提交）`。外链原文的主地址为 `https://example.org/seed/article?id=7`，已确认别名为 `https://example.org/seed/mirror?id=7`，两者指向同一 `resources` 记录；外链草稿保留未规范化的 `original_url` 和推荐理由，不占用原文地址。

`python -m backend.samples.i1 --verify` 只读检查以下断言：7 个账号的角色与板块授权、账号注册时长边界、受限账号有一条生效应限流、甲乙各有公开帖和私稿、8 条样本标题各只出现一次、主地址与别名同源且只对应一篇公开外链帖。脚本结尾也执行同一组检查。

## 实测记录

2026-12-26，Docker Linux，PostgreSQL 18.4 (Debian 18.4-1.pgdg13+1)。DDL 的 UTF-8 LF SHA-256 为 `e6a8967e879b357d4dbef1da1928c665aefaccb23de8e04d6b1bb8a95dab11fc`。

| 场景 | 实测结果 |
| --- | --- |
| 两次空库初始化 | 各 53 表、281 列。字段、约束和索引清单相同 |
| #74 存量库升级 | 在 `ce50a4c` 的表结构中插入已发布帖，升级后草稿版本仍为 8，帖子版本为 1。将帖子版本改为 5 后再次升级，仍为 5 |
| 采纳、外链、批次、选票、首榜、案件、专题与收件 | 两库的正反例均通过，错误分别检查唯一性、外键或检查约束 SQLSTATE |
| 两会话竞争规范地址、当前票、首次结案 | 三次观察到 B 被 A 持锁阻塞。A 提交后 B 均返回 23505，各留一条 |
| 换用新键，A 回滚 | 三次观察到同样阻塞，B 均成功，各留一条 |

### I1-03 迁移、种子与重启复测（2026-12-26）

Windows，PostgreSQL 18.6（官方 Windows x64 二进制，`msvc-19.44.35228`），Python 3.12.7。本机没有 Docker，未直接运行 `python db/verify.py`；`db/schema.sql` 在本次任务中未修改，CI 的 `postgres` 作业仍会运行该脚本。以下结果来自本地 PostgreSQL 18.6 临时实例。

| 检查 | 实测结果 |
| --- | --- |
| 两个独立空库 | `devforum` 与 `devforum_check2` 各执行一次 `alembic upgrade head`：均 54 张表（53 基线 + `alembic_version`）、282 列、469 个约束、96 个索引；版本均为 `0001_i1_baseline` |
| 空库种子 | 两个库均装载 7 个账号、8 个样本帖；`--verify` 断言通过 |
| 旧库接管 | `test_baseline_adopts_existing_schema_without_data_loss` 与 `test_baseline_upgrades_pre_67_74_schema` 通过；已存在帖子保留，缺失的 #67/#74 列与索引补齐 |
| 重复升级/装载 | 已初始化开发库再次 `upgrade head` 无重建、无清空；种子重放后账号/帖子 ID 与总数不变 |
| 应用角色 | `app` 可读样本、可写业务表；`UPDATE audit_logs` 与 `CREATE TABLE` 均因权限不足被拒绝；`alembic_version` 仅 `SELECT` |
| 重启持久化 | 以 `app` 写入草稿 `id=9`（`RESTART-CHECK-DRAFT`，`draft_version=1`），快速停止并启动同一数据目录后，`id`、标题、正文和版本均一致；总帖数 9（8 样本 + 1 重启检查稿）且未重复 |
| 自动化测试 | `python -m pytest -q -ra backend/tests`：**104 passed**（含 #64 的 4 个数据库迁移/种子测试和 #73 的 5 个查重测试）；`python docs/design/check_design.py` 与 `python api/verify.py` 通过 |

测试证明基础数据库约束与冲突行为。实际服务的回执复用、资格计算、鉴权、NFR-01 端到端性能和 NFR-06 通知时限仍需应用联调。
