"""创作者端「我的数据」—— 每个人只看自己。

和 /api/admin 的区别：
- 这里是个人视角："我这个月怎么样"
- admin 是生意视角："我这些用户怎么样"

所以这里所有查询都强制带 user_id 条件，
不是靠前端隐藏，是后端根本不返回别人的数据。
"""

from typing import Optional

from fastapi import APIRouter, Depends

from app.core import db, diagnose_llm, engine
from app.core.context import current_user

router = APIRouter()


@router.get("/overview")
def overview(user_id: Optional[int] = Depends(current_user)) -> dict:
    """我的整体表现。"""
    empty = {
        "counts": {"projects": 0, "drafts": 0},
        "totals": {"reads": 0, "clicks": 0, "orders": 0, "commission": 0},
        "rates": {"ctr": 0, "cvr": 0, "order_rate": 0},
    }
    if user_id is None:
        return empty

    with db.get_conn() as conn:
        projects = conn.execute(
            "SELECT COUNT(*) AS n FROM projects WHERE user_id = ?", (user_id,)
        ).fetchone()["n"]
        drafts = conn.execute(
            "SELECT COUNT(*) AS n FROM drafts WHERE user_id = ?", (user_id,)
        ).fetchone()["n"]

        agg = conn.execute(
            """
            SELECT COALESCE(SUM(m.reads),0) AS reads,
                   COALESCE(SUM(m.clicks),0) AS clicks,
                   COALESCE(SUM(m.orders),0) AS orders,
                   COALESCE(SUM(m.commission),0) AS commission
            FROM metrics m JOIN drafts d ON d.id = m.draft_id
            WHERE d.user_id = ?
            """,
            (user_id,),
        ).fetchone()

    reads, clicks, orders = agg["reads"], agg["clicks"], agg["orders"]

    return {
        "counts": {"projects": projects, "drafts": drafts},
        "totals": {
            "reads": reads, "clicks": clicks, "orders": orders,
            "commission": round(agg["commission"], 2),
        },
        "rates": {
            "ctr": round(clicks / reads * 100, 2) if reads else 0,
            "cvr": round(orders / clicks * 100, 2) if clicks else 0,
            "order_rate": round(orders / reads * 100, 2) if reads else 0,
        },
    }


@router.get("/accounts")
def my_drafts(user_id: Optional[int] = Depends(current_user)) -> dict:
    """我的稿件明细（按表现排序）。个人版没有"账号"概念，返回稿件列表。

    【为什么用子查询而不是 JOIN】
    一篇稿子按天录入，会有多条 metrics。
    LEFT JOIN 会把它展开成多行，同一篇稿子在表格里出现好几次，
    看起来像"重复了"。所以这里按 draft 聚合，每篇只出一行。
    """
    if user_id is None:
        return {"items": []}

    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.title, d.persona, d.created_at,
                   COALESCE((SELECT SUM(m.reads)      FROM metrics m WHERE m.draft_id = d.id), 0) AS reads,
                   COALESCE((SELECT SUM(m.clicks)     FROM metrics m WHERE m.draft_id = d.id), 0) AS clicks,
                   COALESCE((SELECT SUM(m.orders)     FROM metrics m WHERE m.draft_id = d.id), 0) AS orders,
                   COALESCE((SELECT SUM(m.commission) FROM metrics m WHERE m.draft_id = d.id), 0) AS commission,
                   (SELECT COUNT(*) FROM metrics m WHERE m.draft_id = d.id) AS record_days,
                   (SELECT MAX(substr(m.recorded_at, 1, 10)) FROM metrics m WHERE m.draft_id = d.id) AS last_day
            FROM drafts d
            WHERE d.user_id = ?
            ORDER BY commission DESC, d.created_at DESC
            """,
            (user_id,),
        ).fetchall()

    items = []
    for r in rows:
        item = dict(r)
        reads, clicks, orders = item["reads"], item["clicks"], item["orders"]
        item["ctr"] = round(clicks / reads * 100, 2) if reads else 0
        item["cvr"] = round(orders / clicks * 100, 2) if clicks else 0
        items.append(item)

    return {"items": items}


@router.get("/diagnose")
def diagnose_mine(user_id: Optional[int] = Depends(current_user)) -> dict:
    """我自己的归因诊断。"""
    if user_id is None:
        return {"ready": False, "message": "请先登录"}

    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.title, m.reads, m.clicks, m.orders, m.commission
            FROM metrics m JOIN drafts d ON d.id = m.draft_id
            WHERE d.user_id = ?
            ORDER BY m.recorded_at DESC LIMIT 100
            """,
            (user_id,),
        ).fetchall()

    if not rows:
        return {
            "ready": False,
            "message": "还没有数据。先在上方录入你后台导出的数据，再回来看诊断。",
        }

    lines = [
        f"{r['title']},{r['reads']},{r['clicks']},{r['orders']},{r['commission']}"
        for r in rows
    ]
    return {"ready": True, "result": diagnose_llm.diagnose("\n".join(lines)), "row_count": len(rows)}
