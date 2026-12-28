# DevForum 持续集成

[工作流](../.github/workflows/verify.yml) 在每次推送及面向 `dev` 和 `main` 的 PR 上运行。两项任务只读仓库，不使用业务库凭据，不发布服务。各任务最多运行 10 分钟。

| 任务 | 检查内容 | 未通过时如何定位 |
| --- | --- | --- |
| design | 架构决策、ER 图和表字段、追溯关系、OpenAPI 结构、示例及手册一致性。用例库入库后再校验测试映射 | 按报错定位图、字段、链接或操作。改契约后用 `python api/generate_reference.py` 重新生成并一起提交 |
| postgres | 两个空库重复建表及约束正反例。两个会话分别竞争地址、当前票和首次结案，各测提交与回滚 | 先区分镜像拉取失败和 SQL 错误，再检查锁等待及唯一性冲突。保留失败步骤日志 |

## 本地复查

在仓库根目录使用 Python 3.13、独立虚拟环境和已启动的 Docker。镜像标识来自 [数据库验证脚本](../db/verify.py)，脚本运行时禁用自动拉取。测试使用临时容器、内存卷和隔离网络。

```sh
python -m pip install -r .github/requirements-ci.txt
python docs/design/check_design.py
python api/verify.py
python -c "from db.verify import IMAGE; import subprocess; subprocess.run(['docker', 'pull', IMAGE], check=True)"
python db/verify.py
```

存在 `docs/testing` 时另运行 `python docs/testing/check_cases.py`。这一步核对测试设计，业务测试仍须在有应用代码后执行。

[应用工作流](../.github/workflows/i1.yml) 在推送和指向 `dev` 的 PR 上运行，检查部署配置、后端测试、前端测试、生产构建和镜像构建。合并前核对当前提交的检查，失败先修复再复跑。按[协作规范](project-operation-rules.md)，`dev` PR 无需 Review，`main` 发布 PR 须经其他成员批准。
