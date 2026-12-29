# 需求基线与变更

[发布的 SRS v1.0](https://github.com/laiduo12345/SECourseDesign/releases/tag/v1.0) · [需求规格](srs.md) · [需求追溯矩阵](requirements-traceability-v1.md)

## 业务需求

基线为 [#26](https://github.com/laiduo12345/SECourseDesign/pull/26) 合入的 [995284a](https://github.com/laiduo12345/SECourseDesign/commit/995284aebc11c6ff61345df88ca7333baf58adef)。相对该基线，功能需求、非功能要求、用例及业务验收条件均无变更。

## 问答原型澄清

[#39](https://github.com/laiduo12345/SECourseDesign/pull/39) 修订了 [§6.3 问答详情](srs.md#63-问答详情)的配图和说明，经 [#41](https://github.com/laiduo12345/SECourseDesign/pull/41) 合入。价值投票的对象是公开提问帖，只有提问者能采纳答案。[#17](https://github.com/laiduo12345/SECourseDesign/issues/17) 与 [#21](https://github.com/laiduo12345/SECourseDesign/issues/21) 对应的 FR-11、FR-06 及 AC-03、AC-05 均保持原有定义。

接口、重试和权限校验的实现细节见[接口契约](../api/README.md)与[设计评审单](design/review.md)。

## 变更管理

调整用户目标、业务规则或验收条件时，按[协作规范](project-operation-rules.md)在 Issue 中记录申请、影响和评审结论，关联修订与复测 PR。本页保留受影响的需求编号、变更内容、批准依据、关闭记录及发布版本。
