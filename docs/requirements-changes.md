# DevForum 需求基线与变更记录

[发布的 SRS v1.0](https://github.com/laiduo12345/SECourseDesign/releases/tag/v1.0) · [当前 SRS](srs.md) · [需求追溯矩阵](requirements-traceability-v1.md) · [协作规范](project-operation-rules.md)

## 2026-12-28 核对结论

基线为 2026-11-27 [#26](https://github.com/laiduo12345/SECourseDesign/pull/26) 合入的 [995284a](https://github.com/laiduo12345/SECourseDesign/commit/995284aebc11c6ff61345df88ca7333baf58adef)。核对至 [177b6b8](https://github.com/laiduo12345/SECourseDesign/commit/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3)（[#109](https://github.com/laiduo12345/SECourseDesign/pull/109)），**未发现基线发布后新增、删除或改变业务验收条件的需求变更**。22 条 FR、8 条 NFR、24 个 UC 的定义及 13 个 AC 均与基线一致。记录中有一次问答原型纠偏，另有实现层的接口调整。下列分类依据版本差异和已有故事，未补记不存在的历史审批。

### 基线形成

[#26](https://github.com/laiduo12345/SECourseDesign/pull/26) 在定稿时统一注册与匿名写入权限、跨入口查重、评价资格和集中投票窗口，并补齐问卷与故事的对应关系。关联 [#5](https://github.com/laiduo12345/SECourseDesign/issues/5)、[#7](https://github.com/laiduo12345/SECourseDesign/issues/7)、[#14](https://github.com/laiduo12345/SECourseDesign/issues/14)、[#17](https://github.com/laiduo12345/SECourseDesign/issues/17)、[#18](https://github.com/laiduo12345/SECourseDesign/issues/18)、[#23](https://github.com/laiduo12345/SECourseDesign/issues/23)。发布说明列出了早期标签指向及复评修订，核查以 Release 中列明的 [995284a](https://github.com/laiduo12345/SECourseDesign/commit/995284aebc11c6ff61345df88ca7333baf58adef) 为准。

### 基线后唯一的 SRS 修订

| 时间和记录 | 变动 | 依据和影响 |
| --- | --- | --- |
| 2026-12-04 · [#39](https://github.com/laiduo12345/SECourseDesign/pull/39) · [f28dd19](https://github.com/laiduo12345/SECourseDesign/commit/f28dd190eeb4a4f43be00762ac622b7201b64c7a)，12-11 经 [#41](https://github.com/laiduo12345/SECourseDesign/pull/41) 合入 main | §6.3 的旧图和文字容易让人误以为答案可以单独投票。新图将价值投票放到提问帖，答案保留提问者的采纳标记。 | [#17](https://github.com/laiduo12345/SECourseDesign/issues/17) 评价公开帖，[#21](https://github.com/laiduo12345/SECourseDesign/issues/21) 由提问者采纳答案。[FR-06](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L61)、[FR-11](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L66)、[AC-03、AC-05](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L130-L132) 的对象、权限、计数与验收步骤均未改变。 |

对照 [原说明](https://github.com/laiduo12345/SECourseDesign/blob/995284aebc11c6ff61345df88ca7333baf58adef/docs/srs.md?plain=1#L203-L207)、[修订后说明](https://github.com/laiduo12345/SECourseDesign/blob/177b6b83c4cf715d0a002cfb56fc2b9e8b6691c3/docs/srs.md?plain=1#L203-L207) 以及 [问答原型](../assets/srs/ui-question.png)。[#39](https://github.com/laiduo12345/SECourseDesign/pull/39) 记录了图文核对，[#41](https://github.com/laiduo12345/SECourseDesign/pull/41) 列出了关联故事和合并验证。两次 PR 均保留在历史中。

### 与业务需求相关的实现调整

| 记录 | 接口变化 | 沿用的业务约束 |
| --- | --- | --- |
| [#54](https://github.com/laiduo12345/SECourseDesign/pull/54) · [e1c81d3](https://github.com/laiduo12345/SECourseDesign/commit/e1c81d3c80163048be47e6dfd6b5239bacc45c49) | 明确排序、重放回执和当前生效决定 | FR-06、07、15、18。见[概要设计评审单](design/review.md)中的原始意见与复核。 |
| [#106](https://github.com/laiduo12345/SECourseDesign/pull/106) · [c5b3af9](https://github.com/laiduo12345/SECourseDesign/commit/c5b3af9e923532a0b184b222401abcf57af5303c) | 发布时传入 `X-Draft-Version`，旧窗口提交过期版本返回 409。调用方需要同步请求头。 | [#6](https://github.com/laiduo12345/SECourseDesign/issues/6)、[#8](https://github.com/laiduo12345/SECourseDesign/issues/8) 的 FR-04、NFR-02/03。保护作者确认过的稿件和私稿可见性。 |
| [#109](https://github.com/laiduo12345/SECourseDesign/pull/109) · [3668dc1](https://github.com/laiduo12345/SECourseDesign/commit/3668dc1fb641bf56ac8cbc10b3e6c0014b75c875) | 增加 `GET /receipts`，按本人或本人稿号找回推荐回执，读取时复查可见性。 | [#7](https://github.com/laiduo12345/SECourseDesign/issues/7)、[#80](https://github.com/laiduo12345/SECourseDesign/issues/80) 的 FR-05 / UC-05。保留提交结果与原帖入口，未扩大可见范围。 |

## 如何重查和追加

在仓库根目录运行以下命令。第一次检查仅发现 `docs/srs.md` 的 §6.3 和 `assets/srs/ui-question.png` 有差异。

```sh
git log --oneline 995284a..177b6b8 -- docs/srs.md assets/srs
git diff 995284a 177b6b8 -- docs/srs.md assets/srs
```

若后续调整用户目标、业务规则或验收条件，先用 Issue 记录申请理由、影响的 FR/NFR、UC、模型和测试。保留评审人、日期与结论，在关联 PR 同步修订和复测，记录关闭依据及发布版本。尚无结论的申请保持开放。
