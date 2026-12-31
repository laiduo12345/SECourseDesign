# I2-L04 来源配置、修改、启停和查询

[#134](https://github.com/laiduo12345/SECourseDesign/issues/134) · Story #13 · FR-08 / UC-08 / FT-04

实现：[harvest/routes.py](../../../../backend/app/harvest/routes.py)、[harvest/catalog.py](../../../../backend/app/harvest/catalog.py)、[harvest/models.py](../../../../backend/app/harvest/models.py)。测试：[test_sources.py](../../../../backend/tests/intake/test_sources.py) 中的来源配置用例。

| 操作 | 语义 |
| --- | --- |
| `GET /api/v1/sources` | 管理员分页列表，返回 `Source`（`sourceId`、`config`、`nextRunAt`） |
| `POST /api/v1/sources` | 管理员创建，201；省略 `policy` 固定为 `review`，直接传 `auto` 返回 422；同键同体重放不多建来源 |
| `PUT /api/v1/sources/{sourceId}` | 管理员更新；省略 `defaultBoardId` 保留旧值，显式 `null` 清空，错误值/不存在板块拒绝 |

- 校验名称/领域、HTTP(S) 地址、协议、0～100 信誉、正整数周期、启用状态、策略和默认板块；非管理员 403，游客 401。无效周期/地址/信誉/板块不改变原配置。
- 同键换内容 `409 IDEMPOTENCY_CONFLICT`；新键重复订阅地址 `409 STATE_CONFLICT`。修改来源不删除原批次历史，停用来源不能以新键手动采集；恢复启用后可再次排队。
- 来源 ID 幂等键绑定到 `sources/{id}` 目标，创建键绑定到 `sources`。

## 本地验证

```powershell
& $python -m pytest -q backend/tests/intake/test_sources.py -k "new_source or update_source or sources_page"
```

2026-12-31 本地实跑 **4 passed**（L03/L04 文件合计 6 passed）：创建/重放/重复地址/默认人工策略、修改保留与显式清空板块、停用后不能采集、恢复启用可排队、历史 `harvest_runs` 仍可查询、非法参数与原值不变、管理员分页不重不漏。
