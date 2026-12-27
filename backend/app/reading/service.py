from fastapi import Request

from ..errors import Rejected


def catalog(request: Request) -> dict:
    """板块、标签与公开来源（不公开内部订阅配置）。"""
    # TODO(I1-07): 查询可见板块、标签与公开来源。
    return {"boards": [], "tags": [], "sources": []}


def posts(
    request: Request,
    *,
    entry,
    q,
    board_id,
    kind,
    tag,
    quality,
    source,
    sort,
    cursor,
    limit,
    author_id,
) -> dict:
    """组合检索：先按可见性过滤，再组合筛选、排序与游标分页。"""
    # TODO(I1-07): 见 ADR-04 —— 默认按 published_at DESC, id DESC；
    # 游标用上一页末项 (时间, 编号) 严格小于比较，避免多标签命中重复。
    return {"items": [], "nextCursor": None}


def read_post(request: Request, post_id: str) -> dict:
    """查看原帖：每次重查可见性，私稿/隐藏/删除返回 404。"""
    # TODO(I1-07): 查询公开详情并核验可见性。
    raise Rejected(404, "POST_NOT_FOUND", "帖子不存在或不可见。")
