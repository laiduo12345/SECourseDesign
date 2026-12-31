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
```

本次本地结果：**9 passed**（2026-12-31，Python 3.13）。损坏文档抛出 `InvalidFeed`，下一份正常输入可独立解析；K02 worker 继续使用同一 `parse_feed` 返回结构，已有采集接收测试无需改变调用方。
