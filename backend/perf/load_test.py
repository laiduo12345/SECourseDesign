"""I1-16 压测骨架：最新列表与组合搜索的 P95 与 5xx 错误率。

对齐 NFR-01 / QT-01：
- 固定样本：1 万条公开内容、1000 账号、10 板块（由 I1-03 提供可复用测试数据）
- 最新列表与组合搜索分别 20 并发
- 各自预热 1 分钟、压测 5 分钟，每组至少 500 次
- 耗时升序取第 ceil(0.95 * n) 项为 P95；5xx 数 / 总请求数 为错误率
- 通过标准：P95 ≤ 2s 且 5xx < 1%
"""
from __future__ import annotations

import argparse
import math
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def request_once(base: str, path: str) -> tuple[float, int]:
    """单次请求，返回 (耗时秒, 状态码)。客户端失败用 0 表示、单列统计。"""
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(base + path, timeout=10) as resp:
            return time.perf_counter() - start, resp.status
    except urllib.error.HTTPError as exc:
        return time.perf_counter() - start, exc.code
    except Exception:
        return time.perf_counter() - start, 0


def p95(latencies: list[float]) -> float:
    ordered = sorted(latencies)
    idx = math.ceil(0.95 * len(ordered)) - 1
    return ordered[max(0, idx)]


def error_rate(statuses: list[int]) -> float:
    if not statuses:
        return 0.0
    return sum(1 for s in statuses if 500 <= s < 600) / len(statuses)


def run(base: str, path: str, concurrency: int, warmup: int, measure: int) -> None:
    """预热后压测，输出 P95 与错误率。"""
    # TODO(I1-16): 预热与正式记录分开；正式记录不得剔除慢请求；保留原始耗时与状态码。
    # 1) warmup 秒预热（丢弃）
    # 2) measure 秒正式压测，concurrency 个 worker 持续请求
    # 3) 打印：请求数、P95、5xx 错误率、超时/客户端失败数
    raise NotImplementedError("待实现压测主循环")


def main() -> None:
    parser = argparse.ArgumentParser(description="I1-16 压测")
    parser.add_argument("--base", default="http://127.0.0.1:8000/api/v1")
    args = parser.parse_args()
    # TODO(I1-16): 最新列表与组合搜索分别压测；组合搜索用中文短词样本。
    run(args.base, "/posts?entry=latest", concurrency=20, warmup=60, measure=300)
    # run(args.base, "/posts?q=PostgreSQL", concurrency=20, warmup=60, measure=300)


if __name__ == "__main__":
    main()
