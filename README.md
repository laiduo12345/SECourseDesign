# DevForum

DevForum 面向分享工程经验的开发者。成员可以撰写复盘、推荐站外原文、参与问答，版主和管理员负责内容治理。

[本机演示与账号](deploy/README.md#本机演示) · [从零部署](deploy/README.md) · [CI 状态](https://github.com/laiduo12345/SECourseDesign/actions) · [里程碑](https://github.com/laiduo12345/SECourseDesign/milestones) · [版本标签](https://github.com/laiduo12345/SECourseDesign/tags) · [贡献图](https://github.com/laiduo12345/SECourseDesign/graphs/contributors)

## I1 基础社区与投稿

[v0.1.0 交付范围](CHANGELOG.md) · [最终验收与复现步骤](docs/testing/i1/final/README.md) · [故事追溯](docs/testing/story-acceptance.md) · [I1 里程碑](https://github.com/laiduo12345/SECourseDesign/milestone/1)

在仓库根目录运行以下命令。需要 Python 3.11+、Docker、Compose 2.24.4+ 及空闲的 8443 端口。

```sh
python -m pip install "cryptography>=42"
python -m deploy.demo
python -m deploy.demo --verify
```

打开 [本机社区](https://127.0.0.1:8443)，用普通窗口和隐私窗口分别登录 `author` 和 `reader`。本机口令见 `.env.demo-local/login.txt`。作者打开「雾松游标」私稿，读者先搜索确认不可见。作者补齐板块并发布，读者再按关键词和标签找到唯一原帖。继续体验[问答改选和外链复核](deploy/README.md#演示步骤)。

## 项目章程

项目采用增量开发。先以投稿、发布和检索验证原帖与访问权限，再让外部采集、精选治理和知识库共用这套规则。每轮围绕可演示的用户流程验收，分工与风险见[迭代计划与回顾](docs/iterations.md)。

## 项目资料

| 材料 | 入口 |
| --- | --- |
| 需求调研 | [选题与目标](https://github.com/laiduo12345/SECourseDesign/issues/1) · [问卷统计](docs/questionnaire.pdf) · [调研结论与需求取舍](docs/srs.md#21-调研依据与用户故事) |
| 用户故事 | [故事 Issue](https://github.com/laiduo12345/SECourseDesign/issues?q=is%3Aissue%20label%3Astory) · [需求到实现与验收的追溯](docs/testing/story-acceptance.md) |
| 需求规格 | [SRS v1.0 Release](https://github.com/laiduo12345/SECourseDesign/releases/tag/v1.0) · [SRS 正文](docs/srs.md) · [基线与变更](docs/requirements-changes.md) |
| 分析模型 | [分析规约](docs/requirements-analysis.md) · [模型源文件](models/) · [需求追溯矩阵](docs/requirements-traceability-v1.md) |
| 设计与决策 | [概要设计](docs/design/README.md) · [详细设计](docs/detail/README.md) · [ADR](docs/adr/README.md) · [概要评审](docs/design/review.md) · [详细评审](docs/detail/review.md) |
| 部署 | [部署图](models/detail/deployment.svg) · [演示步骤](deploy/README.md#演示步骤) |
| 测试与集成 | [测试计划](docs/testing/README.md) · [用例库](docs/testing/cases.md) · [测试报告](docs/testing/story-acceptance.md#实测结果) · [缺陷跟踪](https://github.com/laiduo12345/SECourseDesign/issues?q=is%3Aissue%20label%3Abug) |

## 开发协作

[协作规范](docs/project-operation-rules.md) · [接口契约](api/README.md) · [前端](frontend/README.md) · [后端](backend/README.md) · [数据库](db/README.md)
