# I2-L03 成员建议内容源与管理员查阅

[#133](https://github.com/laiduo12345/SECourseDesign/issues/133) · Story #13 · FR-08 / UC-08 / QT-02

实现：[harvest/routes.py](../../../../backend/app/harvest/routes.py)、[harvest/catalog.py](../../../../backend/app/harvest/catalog.py)、[harvest/models.py](../../../../backend/app/harvest/models.py)。测试：[test_sources.py](../../../../backend/tests/intake/test_sources.py) 中的建议相关用例。

- `POST /api/v1/source-suggestions`：登录成员提交 `{url, reason}`；校验 HTTP(S) 地址、空/NUL 理由和多余字段；使用现有 `request_receipts` 绑定请求键与请求体。同键同内容重放返回 `{"accepted":true}`，同键换内容返回 `409 IDEMPOTENCY_CONFLICT`，不新增建议。
- `GET /api/v1/source-suggestions`：仅管理员，按记录编号倒序，`cursor` / `limit` 分页；返回 `id`、`memberId` 与 `suggestion` 的 `url/reason`。
- 提交只写 `source_suggestions`，不创建正式 `sources`、不触发 `harvest_runs` 或自动发布。

## 本地验证

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://<owner>@127.0.0.1:<port>/devforum_test"
& $python -m pytest -q backend/tests/intake/test_sources.py -k "suggestion"
```

2026-12-31 本地实跑（PostgreSQL 18.6，独立 `_test` 库）**2 passed**：有效成员提交、同键重放、同键换内容 409、非法 URL/空理由/缺字段/多余字段 422、游客 401、普通成员读管理列表 403、管理员分页无重复/无遗漏；提交前后 `sources` 和 `harvest_runs` 计数均为 0，仅 `source_suggestions` 增加 1/3。
