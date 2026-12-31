# I2-L01 离线 RSS/Atom 解析

[#131](https://github.com/laiduo12345/SECourseDesign/issues/131) · Story #14 · FR-09 / UC-09 / QT-08

实现：[backend/app/harvest/feed.py](../../../../backend/app/harvest/feed.py)，测试：[test_feed_parser.py](../../../../backend/tests/harvest/test_feed_parser.py)。

`parse_feed(xml_bytes, "rss" | "atom")` 只接收本地 XML 字节与协议，不发网络请求、不写数据库、不读取时钟。返回值是以稳定条目标识的 SHA-256 为键的映射，字段统一为 `title`、`originalUrl`、`authorName`、`publishedAt`、`summary`。缺少可选字段（作者、时间、摘要）时不写该键；缺少原文链接时不写 `originalUrl`，但条目仍保留给待审/补链流程，绝不使用订阅源的 channel/feed 地址替代。

## 脱敏样例与预期输出

| 文件 | 用途 |
| --- | --- |
| [rss.xml](../../../../backend/samples/fixtures/i2/feed_parser/rss.xml) / [expected-rss.json](../../../../backend/samples/fixtures/i2/feed_parser/expected-rss.json) | RSS 正常条目、缺原文链接条目、只有 `content:encoded` 摘要的条目 |
| [atom.xml](../../../../backend/samples/fixtures/i2/feed_parser/atom.xml) / [expected-atom.json](../../../../backend/samples/fixtures/i2/feed_parser/expected-atom.json) | Atom 正常条目（继承源级作者、优先 published）、缺链接条目（独立作者、content 摘要） |
| `malformed.xml` | XML 损坏 |
| `doctype.xml` | 带 DTD/实体定义，拒绝解析 |
| `duplicate-guid.xml` | 同一标识对应不一致字段，拒绝解析 |

预期 JSON 由实际解析结果核对，包含：带时区时间统一为 UTC ISO；RSS RFC 822 时间与时区偏移可解析；作者/时间缺失不虚构；`guid isPermaLink="false"` 和 Atom self 链接不作为原文地址；重复解析结果一致。

## 复跑

```powershell
$python = (Resolve-Path backend/.venv/Scripts/python.exe).Path
& $python -m pytest -q backend/tests/harvest/test_feed_parser.py
# 以下联测还需要 TEST_DATABASE_URL 指向独立 PostgreSQL 18 测试库
& $python -m pytest -q backend/tests/harvest/test_feed_parser.py backend/tests/intake/test_harvest.py backend/tests/intake/test_harvest_recovery.py
```

2026-12-31 在 Python 3.13 和 PostgreSQL 18.6 上联测，**36 项通过**。RSS 2.0、RSS 1.0 和 Atom 按各自的命名空间取正文，扩展中的图片标题、评论链接不会覆盖文章标题和地址。无法作为 HTTP(S) 地址的 GUID 只参与标识计算。采集测试进一步检查自动发布后数据库中的公开帖标题。
