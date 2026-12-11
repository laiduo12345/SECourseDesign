# DevForum 分析类 CRC 卡

## CL-01 账号、权限与社区内容

[查看类图源文件](../models/class-community.mmd)

| 类 | 职责与边界 | 主要协作者 | 对应用例 |
| --- | --- | --- | --- |
| <a id="crc-member"></a>成员 `Member` | 用账号和注册时间识别操作人。登录产生会话，投稿、回答和个人记录均能查回所属成员。 | [会话](#crc-session)、[角色](#crc-role)、[个人资料](#crc-profile) | [UC-01](requirements-traceability-v1.md#uc-01)、[UC-02](requirements-traceability-v1.md#uc-02)、[UC-04](requirements-traceability-v1.md#uc-04) |
| <a id="crc-session"></a>会话 `Session` | 保存有效期和退出失效时间。受保护操作开始时核验会话，退出后拒绝沿用旧会话写入。 | [成员](#crc-member) | [UC-01](requirements-traceability-v1.md#uc-01)、[UC-22](requirements-traceability-v1.md#uc-22) |
| <a id="crc-profile"></a>个人资料 `Profile` | 保存昵称、头像、简介、技术栈。只允许本人修改，对访问者展示可读的公开作品和贡献。 | [成员](#crc-member)、[帖子](#crc-post) | [UC-02](requirements-traceability-v1.md#uc-02) |
| <a id="crc-role"></a>角色 `Role` | 表达成员具有的角色，供业务动作核对权限。板块管辖范围由授权记录补充。 | [成员](#crc-member)、[板块授权](#crc-boardgrant) | [UC-18](requirements-traceability-v1.md#uc-18)、[UC-22](requirements-traceability-v1.md#uc-22) |
| <a id="crc-boardgrant"></a>板块授权 `BoardGrant` | 把版主与获授权板块对应，处置帖子或回复前核对目标板块。 | [成员](#crc-member)、[板块](#crc-board)、[处置决定](#crc-moderationdecision) | [UC-17](requirements-traceability-v1.md#uc-17)、[UC-18](requirements-traceability-v1.md#uc-18)、[UC-22](requirements-traceability-v1.md#uc-22) |
| <a id="crc-board"></a>板块 `Board` | 标识帖子所在的技术板块，作为列表入口和版主授权的范围。 | [帖子](#crc-post)、[板块授权](#crc-boardgrant) | [UC-04](requirements-traceability-v1.md#uc-04)、[UC-07](requirements-traceability-v1.md#uc-07)、[UC-18](requirements-traceability-v1.md#uc-18) |
| <a id="crc-post"></a>帖子 `Post` | 保存作者、板块、类型及发布、推荐、回复状态。发布前校验资料，向检索、专题和直链提供一致的可见性判断。 | [成员](#crc-member)、[板块](#crc-board)、[原文资源](#crc-resource)、[知识条目](#crc-knowledgeentry) | [UC-04](requirements-traceability-v1.md#uc-04)、[UC-05](requirements-traceability-v1.md#uc-05)、[UC-07](requirements-traceability-v1.md#uc-07)、[UC-18](requirements-traceability-v1.md#uc-18) |
| <a id="crc-comment"></a>评论与回复 `Comment` | 保存评论正文、所属帖、撰写人和父回复。单条回复可被隐藏，展示时同时检查所属帖。 | [成员](#crc-member)、[帖子](#crc-post)、[举报案件](#crc-report) | [UC-06](requirements-traceability-v1.md#uc-06)、[UC-17](requirements-traceability-v1.md#uc-17)、[UC-18](requirements-traceability-v1.md#uc-18) |
| <a id="crc-answer"></a>答案 `Answer` | 保存本题下的答案及答主，供提问者采纳，供通知事件确定接收者。 | [成员](#crc-member)、[帖子](#crc-post)、[采纳记录](#crc-adoption) | [UC-06](requirements-traceability-v1.md#uc-06)、[UC-20](requirements-traceability-v1.md#uc-20) |
| <a id="crc-adoption"></a>采纳记录 `Adoption` | 记录每次实际采纳的答案与时间，保留历史。更换时切换问题唯一的当前项，并为本次答主产生通知依据。 | [帖子](#crc-post)、[答案](#crc-answer)、[采纳请求回执](#crc-adoptionrequest)、[通知事件](#crc-notification) | [UC-06](requirements-traceability-v1.md#uc-06)、[UC-20](requirements-traceability-v1.md#uc-20) |
| <a id="crc-adoptionrequest"></a>采纳请求回执 `AdoptionRequest` | 按问题与请求标识保存目标答案和首次结果。旧请求重放返回原回执，同一标识改传其他答案时报告冲突。 | [帖子](#crc-post)、[采纳记录](#crc-adoption) | [UC-06](requirements-traceability-v1.md#uc-06) |
| <a id="crc-tag"></a>标签 `Tag` | 标识帖子采用的标签，供读者组合筛选或按标签订阅。 | [帖子](#crc-post)、[关注](#crc-follow)、[内容查询](#crc-readingquery) | [UC-03](requirements-traceability-v1.md#uc-03)、[UC-07](requirements-traceability-v1.md#uc-07) |
| <a id="crc-bookmark"></a>收藏 `Bookmark` | 保存成员与帖子的收藏关系。重复收藏沿用已有关系，取消只影响本人收藏夹。 | [成员](#crc-member)、[帖子](#crc-post) | [UC-03](requirements-traceability-v1.md#uc-03)、[UC-11](requirements-traceability-v1.md#uc-11) |
| <a id="crc-follow"></a>关注 `Follow` | 将订阅指向作者、标签或来源之一。取消一项后，其他订阅仍可命中同一帖子。 | [成员](#crc-member)、[标签](#crc-tag)、[内容源](#crc-source)、[内容查询](#crc-readingquery) | [UC-03](requirements-traceability-v1.md#uc-03)、[UC-07](requirements-traceability-v1.md#uc-07) |
| <a id="crc-browsinghistory"></a>浏览历史 `BrowsingHistory` | 记录本人最近一次成功访问帖子的时间。仅本人可查看或清理，回显前复查帖子可读性。 | [成员](#crc-member)、[帖子](#crc-post) | [UC-03](requirements-traceability-v1.md#uc-03)、[UC-07](requirements-traceability-v1.md#uc-07) |
| <a id="crc-readingquery"></a>内容查询 `ReadingQuery` | 组合入口、关键词、标签、来源等条件，先筛选可读结果再排序分页。个人关注流对多路命中去重。 | [帖子](#crc-post)、[关注](#crc-follow)、[知识条目](#crc-knowledgeentry) | [UC-03](requirements-traceability-v1.md#uc-03)、[UC-07](requirements-traceability-v1.md#uc-07)、[UC-15](requirements-traceability-v1.md#uc-15) |

## CL-02 外链推荐、采集与候选审核

[查看类图源文件](../models/class-intake.mmd)

| 类 | 职责与边界 | 主要协作者 | 对应用例 |
| --- | --- | --- | --- |
| <a id="crc-recommendation"></a>外链推荐记录 `Recommendation` | 保留成员提交的标题、来源、板块、理由及所用草稿，跟踪本次推荐的处理结果。 | [成员](#crc-member)、[帖子](#crc-post)、[外部条目处理记录](#crc-intakerecord) | [UC-05](requirements-traceability-v1.md#uc-05) |
| <a id="crc-intakerecord"></a>外部条目处理记录 `IntakeRecord` | 记录推荐、采集或种子导入的一次输入和回执。识别重放，关联已确定的原文或复用的候选。 | [外链推荐记录](#crc-recommendation)、[采集任务](#crc-harvestrun)、[种子导入](#crc-seedimport)、[原文地址](#crc-address)、[待发布候选](#crc-candidate)、[原文资源](#crc-resource) | [UC-05](requirements-traceability-v1.md#uc-05)、[UC-09](requirements-traceability-v1.md#uc-09)、[UC-10](requirements-traceability-v1.md#uc-10)、[UC-23](requirements-traceability-v1.md#uc-23) |
| <a id="crc-resource"></a>原文资源 `Resource` | 用规范地址或确认的别名识别原文，再按标题和摘要检查疑似重复。保留同一原文与公开帖的对应关系。 | [原文地址](#crc-address)、[内容版本](#crc-version)、[帖子](#crc-post)、[外部条目处理记录](#crc-intakerecord) | [UC-05](requirements-traceability-v1.md#uc-05)、[UC-09](requirements-traceability-v1.md#uc-09)、[UC-10](requirements-traceability-v1.md#uc-10) |
| <a id="crc-address"></a>原文地址 `Address` | 保存规范 URL 和它作为主地址、别名或尚未归属地址的身份，使不同输入能找到同一原文或待审项。 | [原文资源](#crc-resource)、[待发布候选](#crc-candidate)、[外部条目处理记录](#crc-intakerecord) | [UC-05](requirements-traceability-v1.md#uc-05)、[UC-09](requirements-traceability-v1.md#uc-09) |
| <a id="crc-version"></a>内容版本 `Version` | 保留同源更新的标题、摘要和原文时间，使公开帖引用的版本在之后仍能核对。 | [原文资源](#crc-resource)、[帖子](#crc-post) | [UC-09](requirements-traceability-v1.md#uc-09) |
| <a id="crc-source"></a>内容源 `Source` | 保存订阅地址、启停、周期、领域、信誉与发布策略。新源默认审核，停用后下一轮停止拉取。 | [采集任务](#crc-harvestrun)、[待发布候选](#crc-candidate)、[原文资源](#crc-resource) | [UC-08](requirements-traceability-v1.md#uc-08)、[UC-09](requirements-traceability-v1.md#uc-09)、[UC-10](requirements-traceability-v1.md#uc-10) |
| <a id="crc-sourcesuggestion"></a>来源建议 `SourceSuggestion` | 保留成员建议的来源地址与推荐理由，交管理员决定是否维护为正式内容源。 | [成员](#crc-member)、[内容源](#crc-source) | [UC-08](requirements-traceability-v1.md#uc-08) |
| <a id="crc-seedimport"></a>种子导入 `SeedImport` | 记录团队遴选理由，将同批种子分别交给条目处理记录留存结果。 | [外部条目处理记录](#crc-intakerecord) | [UC-10](requirements-traceability-v1.md#uc-10) |
| <a id="crc-harvestrun"></a>采集任务 `HarvestRun` | 按来源和批次记录进度、自动重试及新增、重复、失败计数。恢复时根据逐条结果补齐缺项。 | [内容源](#crc-source)、[外部条目处理记录](#crc-intakerecord)、[审计记录](#crc-audit) | [UC-09](requirements-traceability-v1.md#uc-09)、[UC-21](requirements-traceability-v1.md#uc-21)、[UC-23](requirements-traceability-v1.md#uc-23) |
| <a id="crc-candidate"></a>待发布候选 `Candidate` | 保存送审理由与待补元数据。核对原文、来源和输入，依审核决定通过、关联原帖或退回，必要时并入待审项。 | [外部条目处理记录](#crc-intakerecord)、[原文资源](#crc-resource)、[内容源](#crc-source)、[审核决定](#crc-decision) | [UC-05](requirements-traceability-v1.md#uc-05)、[UC-09](requirements-traceability-v1.md#uc-09)、[UC-10](requirements-traceability-v1.md#uc-10) |
| <a id="crc-decision"></a>审核决定 `Decision` | 记录管理员对待发布候选作出的首个有效决定与理由，同步回执并留下审计依据。 | [成员](#crc-member)、[待发布候选](#crc-candidate)、[外部条目处理记录](#crc-intakerecord)、[审计记录](#crc-audit) | [UC-05](requirements-traceability-v1.md#uc-05)、[UC-10](requirements-traceability-v1.md#uc-10)、[UC-21](requirements-traceability-v1.md#uc-21) |
| <a id="crc-aisuggestion"></a>AI 建议（E，可选） `AiSuggestion` | 在可选扩展中保留建议来源、摘要或标签，允许编辑或丢弃，超时后候选仍可人工审核。 | [待发布候选](#crc-candidate)、[审核决定](#crc-decision) | [UC-24](requirements-traceability-v1.md#uc-24) |

## CL-03 评价、精选与社区治理

[查看类图源文件](../models/class-governance.mmd)

| 类 | 职责与边界 | 主要协作者 | 对应用例 |
| --- | --- | --- | --- |
| <a id="crc-valuevote"></a>价值评价 `ValueVote` | 保存某成员对某帖的当前选择及历史。撤回或改向结束原选择，同向重试沿用首次回执。 | [成员](#crc-member)、[帖子](#crc-post)、[单次评价提交](#crc-votesubmission) | [UC-11](requirements-traceability-v1.md#uc-11)、[UC-19](requirements-traceability-v1.md#uc-19) |
| <a id="crc-votesubmission"></a>单次评价提交 `VoteSubmission` | 记录单次评价的方向、接收时间和顺序、当时资格及状态。仅当前待复核的提交能经复核生效。 | [价值评价](#crc-valuevote)、[信任等级](#crc-trust)、[评价复核决定](#crc-votereview) | [UC-11](requirements-traceability-v1.md#uc-11)、[UC-12](requirements-traceability-v1.md#uc-12)、[UC-13](requirements-traceability-v1.md#uc-13)、[UC-19](requirements-traceability-v1.md#uc-19) |
| <a id="crc-votereview"></a>评价复核决定 `VoteReview` | 记录管理员对指定提交的确认或剔除及理由，保留首次有效复核，避免对旧票重复计数。 | [单次评价提交](#crc-votesubmission)、[成员](#crc-member)、[审计记录](#crc-audit) | [UC-11](requirements-traceability-v1.md#uc-11)、[UC-19](requirements-traceability-v1.md#uc-19) |
| <a id="crc-trust"></a>信任等级 `Trust` | 根据注册时长、公开贡献和获评判断操作时的资格与信誉层级，结合当前账号处置判断可执行动作。 | [成员](#crc-member)、[账号处置](#crc-accountrestriction)、[单次评价提交](#crc-votesubmission) | [UC-11](requirements-traceability-v1.md#uc-11)、[UC-12](requirements-traceability-v1.md#uc-12)、[UC-19](requirements-traceability-v1.md#uc-19) |
| <a id="crc-accountrestriction"></a>账号处置 `AccountRestriction` | 保留限流、禁言或封禁的生效区间，参与当前资格判断并为权限调整留下记录。 | [成员](#crc-member)、[信任等级](#crc-trust)、[审计记录](#crc-audit) | [UC-18](requirements-traceability-v1.md#uc-18)、[UC-19](requirements-traceability-v1.md#uc-19)、[UC-21](requirements-traceability-v1.md#uc-21) |
| <a id="crc-personalfilter"></a>不感兴趣 `PersonalFilter` | 将成员对帖子的“不感兴趣”保存为个人偏好，仅过滤本人的推荐与关注展示。 | [成员](#crc-member)、[帖子](#crc-post)、[内容查询](#crc-readingquery) | [UC-07](requirements-traceability-v1.md#uc-07)、[UC-11](requirements-traceability-v1.md#uc-11)、[UC-13](requirements-traceability-v1.md#uc-13) |
| <a id="crc-nomination"></a>精选提名 `Nomination` | 记录具备资格者对公开帖的提名及理由，供同帖建立或复用精选候选。 | [成员](#crc-member)、[帖子](#crc-post)、[精选候选](#crc-featuredcandidate) | [UC-11](requirements-traceability-v1.md#uc-11)、[UC-12](requirements-traceability-v1.md#uc-12) |
| <a id="crc-featuredcandidate"></a>精选候选 `FeaturedCandidate` | 保存公开帖入池的依据，交管理员裁定，同帖至多有一个当前候选。 | [帖子](#crc-post)、[精选提名](#crc-nomination)、[精选与降权决定](#crc-featureddecision) | [UC-12](requirements-traceability-v1.md#uc-12)、[UC-13](requirements-traceability-v1.md#uc-13) |
| <a id="crc-featureddecision"></a>精选与降权决定 `FeaturedDecision` | 记录精选通过、退回、降权或恢复的理由与时间。恢复原精选资格时可查回原批准时间。 | [帖子](#crc-post)、[精选候选](#crc-featuredcandidate)、[审计记录](#crc-audit)、[通知事件](#crc-notification) | [UC-12](requirements-traceability-v1.md#uc-12)、[UC-13](requirements-traceability-v1.md#uc-13)、[UC-20](requirements-traceability-v1.md#uc-20) |
| <a id="crc-featuredlist"></a>精选首页榜单 `FeaturedList` | 按配置时区记录榜单日期与发布时间。发布时统一登记常规位和探索位，重试复用已发布榜单。 | [首页展示项](#crc-featuredplacement)、[帖子](#crc-post) | [UC-07](requirements-traceability-v1.md#uc-07)、[UC-13](requirements-traceability-v1.md#uc-13) |
| <a id="crc-featuredplacement"></a>首页展示项 `FeaturedPlacement` | 保存某份榜单中一个帖子的展示位置和顺序。常规位与探索位都计入该帖的首次展示历史。 | [精选首页榜单](#crc-featuredlist)、[帖子](#crc-post) | [UC-07](requirements-traceability-v1.md#uc-07)、[UC-13](requirements-traceability-v1.md#uc-13) |
| <a id="crc-report"></a>举报案件 `Report` | 保存举报对象、类别、证据摘要和优先级。按管辖范围受理或移交，只接受首个有效结案。 | [成员](#crc-member)、[帖子](#crc-post)、[评论与回复](#crc-comment)、[处置决定](#crc-moderationdecision) | [UC-17](requirements-traceability-v1.md#uc-17)、[UC-18](requirements-traceability-v1.md#uc-18) |
| <a id="crc-moderationdecision"></a>处置决定 `ModerationDecision` | 记录有权操作者、目标、动作和理由。直接版务可独立发生，案件复核恢复时新增决定并关联原决定。 | [举报案件](#crc-report)、[板块授权](#crc-boardgrant)、[帖子](#crc-post)、[评论与回复](#crc-comment)、[审计记录](#crc-audit)、[通知事件](#crc-notification) | [UC-17](requirements-traceability-v1.md#uc-17)、[UC-18](requirements-traceability-v1.md#uc-18)、[UC-21](requirements-traceability-v1.md#uc-21) |
| <a id="crc-audit"></a>审计记录 `Audit` | 保存人工账号或任务号、时间、目标、前后状态与理由。支持从处置或汇总反查原操作，普通成员无权改写。 | [处置决定](#crc-moderationdecision)、[精选与降权决定](#crc-featureddecision)、[评价复核决定](#crc-votereview)、[采集任务](#crc-harvestrun) | [UC-10](requirements-traceability-v1.md#uc-10)、[UC-12](requirements-traceability-v1.md#uc-12)、[UC-17](requirements-traceability-v1.md#uc-17)、[UC-18](requirements-traceability-v1.md#uc-18)、[UC-21](requirements-traceability-v1.md#uc-21) |

## CL-04 专题知识库、周报与站内通知

[查看类图源文件](../models/class-library-notifications.mmd)

| 类 | 职责与边界 | 主要协作者 | 对应用例 |
| --- | --- | --- | --- |
| <a id="crc-topic"></a>技术专题 `Topic` | 保存专题封面与简介，由管理员编排目录及条目顺序。 | [成员](#crc-member)、[专题条目](#crc-topicentry) | [UC-14](requirements-traceability-v1.md#uc-14) |
| <a id="crc-topicentry"></a>专题条目 `TopicEntry` | 记录知识条目在专题中的位置。同一专题内同一原帖只收录一次，原帖恢复后沿用原引用。 | [技术专题](#crc-topic)、[知识条目](#crc-knowledgeentry) | [UC-14](requirements-traceability-v1.md#uc-14)、[UC-15](requirements-traceability-v1.md#uc-15) |
| <a id="crc-knowledgeentry"></a>知识条目 `KnowledgeEntry` | 引用原帖并取得来源，保存过时标记。公开检索和详情按读者权限复查原帖，展示适用版本及勘误。 | [帖子](#crc-post)、[专题条目](#crc-topicentry)、[勘误](#crc-correction)、[内容查询](#crc-readingquery) | [UC-14](requirements-traceability-v1.md#uc-14)、[UC-15](requirements-traceability-v1.md#uc-15) |
| <a id="crc-correction"></a>勘误 `Correction` | 保存适用版本、说明和记录时间，帮助读者判断历史经验是否仍适用。 | [知识条目](#crc-knowledgeentry) | [UC-15](requirements-traceability-v1.md#uc-15) |
| <a id="crc-digest"></a>社区周报（E） `Digest` | 在扩展阶段汇总当期可见精选，保留草稿和发布状态。确认发布产生一次对应通知事件。 | [帖子](#crc-post)、[通知事件](#crc-notification) | [UC-16](requirements-traceability-v1.md#uc-16)、[UC-20](requirements-traceability-v1.md#uc-20) |
| <a id="crc-notification"></a>通知事件 `Notification` | 标识一次业务事件、来源、发生时间与接收者。采纳事件从当次采纳记录确定答主，向每个接收者各投递一次。 | [采纳记录](#crc-adoption)、[精选与降权决定](#crc-featureddecision)、[处置决定](#crc-moderationdecision)、[社区周报（E）](#crc-digest)、[收件记录](#crc-inboxitem) | [UC-06](requirements-traceability-v1.md#uc-06)、[UC-16](requirements-traceability-v1.md#uc-16)、[UC-17](requirements-traceability-v1.md#uc-17)、[UC-20](requirements-traceability-v1.md#uc-20) |
| <a id="crc-inboxitem"></a>收件记录 `InboxItem` | 保存某次事件对某成员的实际投递、已读和归档状态。重复投递沿用原记录，成员只能访问本人收件箱。 | [成员](#crc-member)、[通知事件](#crc-notification) | [UC-20](requirements-traceability-v1.md#uc-20) |

## 用例走查

**UC-05 / UC-10，两个成员推荐疑似相同的外链。** 从「外链推荐记录」把输入交给「外部条目处理记录」，再由「原文地址」和「原文资源」判断是否已有同一原文。遇到疑似重复时，输入关联到「待发布候选」，公开列表暂不增加帖子。管理员确认重复，由「审核决定」把各次回执关联原帖。如果确认是独立作品且满足发布条件，则只生成一个公开结果。沿 [SQ-01](../models/sequence-external-recommendation.mmd) 和 [ST-02](../models/state-intake-candidate.mmd) 检查重复提交审核的结果。

**UC-17 / UC-18，已入专题的帖子被隐藏后恢复。** 「举报案件」保存举报当时的证据，「板块授权」确定谁有权处理，「处置决定」记录首次有效结案。「帖子」变为隐藏后，「知识条目」仍引用同一对象，公开专题和旧直链均无法显示正文。复核恢复时产生关联原决定的新记录，读者可从原链接打开同一帖。「审计记录」应能还原这两次决定。见 [SQ-04](../models/sequence-report-restore.mmd) 和 [ST-03](../models/state-report.mmd)。
