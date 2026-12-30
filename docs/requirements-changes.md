# 需求基线与变更

[发布的 SRS v1.0](https://github.com/laiduo12345/SECourseDesign/releases/tag/v1.0) · [需求规格](srs.md) · [需求追溯矩阵](requirements-traceability-v1.md)

## 业务需求

基线为 [#26](https://github.com/laiduo12345/SECourseDesign/pull/26) 合入的 [995284a](https://github.com/laiduo12345/SECourseDesign/commit/995284aebc11c6ff61345df88ca7333baf58adef)。相对该基线，功能需求、非功能要求、用例及业务验收条件均无变更。

## 问答原型澄清

[#39](https://github.com/laiduo12345/SECourseDesign/pull/39) 修订了 [§6.3 问答详情](srs.md#63-问答详情)的配图和说明，经 [#41](https://github.com/laiduo12345/SECourseDesign/pull/41) 合入。价值投票的对象是公开提问帖，只有提问者能采纳答案。[#17](https://github.com/laiduo12345/SECourseDesign/issues/17) 与 [#21](https://github.com/laiduo12345/SECourseDesign/issues/21) 对应的 FR-11、FR-06 及 AC-03、AC-05 均保持原有定义。

接口、重试和权限校验的实现细节见[接口契约](../api/README.md)与[设计评审单](design/review.md)。

## I2-K01 待评审的接口与业务差异

[#130](https://github.com/laiduo12345/SECourseDesign/issues/130) 需要让各模块独立开发，并在同一组数据上复验。以下内容已用于[联调契约与样本](testing/i2/130/README.md)。需求基线仍按现行 SRS，团队评审和发布结论以关联 PR 的实际记录为准。

| 依据与影响 | 差异 | 复评与验收 |
| --- | --- | --- |
| FR / UC-08～10，DD-02，FT-04 | ER-02 已把领域定义为技术领域。修正接口误写的域名。建议每个来源设默认板块，信誉范围 0～100，自动发布至少 80 分 | 分别验证 79、80 分，缺板块、人工策略、停用与重复输入。门槛及归属规则需人工确认 |
| FR / UC-10、21，NFR-07 | 区分批次首次结果与当前回执，管理员查看每份输入。人工经办人与自动任务标识互斥 | 同一候选含两来源、三批次及一份成员输入。逐条关联，成员看不到他人明细 |
| FR / UC-11～13，DD-03，AC-03 | 补充本人方向。建议批准时仅填公开入选理由，恢复沿用原文，其他管理理由不公开 | 检查换人、撤回、恢复和旧记录。公开范围需人工确认。集中投票依 FR-19、AT-11 留在 I3 |

以上用例区分接口样本与后续业务联调。若评审确认变更验收口径，同步更新 SRS、追溯矩阵及相应用例，并保留人工意见、修改、复测和关闭依据。

## 变更管理

调整用户目标、业务规则或验收条件时，按[协作规范](project-operation-rules.md)在 Issue 中记录申请、影响和评审结论，关联修订与复测 PR。本页保留受影响的需求编号、变更内容、批准依据、关闭记录及发布版本。
