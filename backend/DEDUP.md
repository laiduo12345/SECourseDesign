# I1-12 URL 规范化、别名查找与相似度判定 · #73

实现入口：[backend/app/dedup.py](app/dedup.py)。测试：[backend/tests/dedup/test_dedup.py](tests/dedup/test_dedup.py)。算法依据：[SRS §3.4](../docs/srs.md) 的「地址与内容查重」和 [AC-10](../docs/srs.md)。

该模块只处理字符串和调用方传入的数据库连接，不联网、不自行提交事务；#78 的接收事务在持有地址锁/比较锁期间调用它。

## 规范化

`normalize_url(raw_url)` 接收带主机名的绝对 HTTP(S) 地址。显式端口须为 1 到 65535 的十进制整数。地址中不能有空白、ASCII 控制字符或反斜杠。输入不合法时抛出 `ValueError`，由调用方作为输入错误处理。

1. 只把协议和主机名转小写（保留用户信息、端口和 IPv6 方括号语法）。
2. 去除 `#` 锚点和所有 `utm_*` 查询参数（键名按百分号解码后不区分大小写匹配）。
3. 保留路径大小写、业务参数、查询参数原有顺序和原有百分号编码；不重排、不自行追加排序键。
4. 没有查询参数时不保留尾部 `?`；重复处理返回同一结果。

| 输入 | 规范地址 | 说明 |
| --- | --- | --- |
| `https://EXAMPLE.org/A?id=7&utm_source=feed#p` | `https://example.org/A?id=7` | 大小写、锚点、追踪参数 |
| `https://example.org/A?id=7` | `https://example.org/A?id=7` | 再次规范化不变 |
| `https://example.org/a?id=7` | `https://example.org/a?id=7` | 与 `/A` 保持可区分 |
| `https://example.org/A?id=8` | `https://example.org/A?id=8` | 与 `id=7` 保持可区分 |
| `https://EXAMPLE.org:8443/A?b=2&utm_source=x&a=1` | `https://example.org:8443/A?b=2&a=1` | 保留端口和参数顺序 |
| `https://example.org/utm_source/x` | 原样不变 | 只处理查询参数，不改路径 |

## 相似度

`compare_articles(left_title, left_summary, right_title, right_summary)`：

- 只有双方都有**非空**摘要时，比较 `标题+摘要`；否则只比较标题。推荐理由不是参数，不会影响结果。
- 文本先转小写，再去掉空白和 Unicode 标点（类别 `P*`），然后取全部相邻字符二元组组成**去重集合**。
- 相似度 = `|交集| / |并集|`，用精确整数判定：`交集 > 0 且 交集×5 ≥ 并集×4` 即达到 0.80，不使用四舍五入的浮点数。
- 任一方不足两字时，只有两边都是相同非空文本才记为 `1/1`，其余为 0（空串不匹配）。

| 左 | 右 | 交集/并集 | 判定 |
| --- | --- | --- | --- |
| `ABCDE` | `ABCDEF` | 4/5 = 0.80 | 达到阈值，需送审 |
| `ABCDE` | `ABCDEFG` | 4/6 ≈ 0.67 | 不送审 |
| `AAAA` | `AAAA` | 1/1 | 重复片段只计一次 |
| `A` | `A` | 1/1 | 相同非空单字符匹配 |
| 空串 | 空串 / 非空 | 0 | 不匹配 |
| `ABC` + 摘要 `DEF` | `ABC` + 摘要 `XYZ` | 2/8 | 双方有摘要都在比较范围内 |
| `ABCDE` + 摘要 `K` | `ABCDEF` + 摘要 `K` | 4/7 | 摘要参与后不达阈值 |

## 数据库适配器

`UrlDedupPolicy` 提供 #78 的 `DedupPolicy` 约定：

| 方法 | 行为 |
| --- | --- |
| `normalize(raw_url)` | 调用 `normalize_url`，不做网络访问 |
| `lookup(db, normalized_url)` | 查 `resource_addresses`，返回命中的**地址行 ID**（主地址和别名命中的是各自地址行，但 `resource_id` 相同）；未命中返回 `None` |
| `matches(db, title, summary)` | 对每个 `resource_id` 取 `resource_versions` 中修订号最大的当前版本，返回达到阈值的 `Match(resource_id, intersection, union)`；每个资源一条，无匹配返回空列表 |

#78 合并后可在应用工厂注入：

```python
from backend.app.dedup import UrlDedupPolicy

create_app(settings, intake_policy=UrlDedupPolicy())
```

比较使用传入的 `Connection` 和调用方事务，没有另开连接，也没有“查重失败按无匹配处理”的降级分支；数据库异常会向上抛出。`matches` 按资源最新版本比较，这与模型中的“当前标题/摘要”一致。

## 验证记录

```sh
python -m pytest -q backend/tests/dedup
```

2026-12-26，本地 PostgreSQL 18.6：`5 passed`；同一分支完整后端套件 `104 passed`（含 #64 的 4 个数据库测试）。覆盖正常/边界样例、幂等、大小写/标点/查询参数、摘要参与、重复片段、空串/单字符、主地址/别名同源、阈值 4/5 与 4/6、最新版本替换旧版本以及无匹配返回空列表。完整后端套件见 [数据库复测记录](../db/README.md) 的 I1-03 小节。
