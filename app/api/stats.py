"""数据录入 —— 稿子发布后的表现。

【重要：数据按用户隔离】
每个用户只能看到、只能录自己的数据。
靠 user_id 做隔离，不靠前端隐藏。

【为什么必须手动录】
抖音/小红书/千川的订单数据接口需要企业资质和权限审核，
个人开发者拿不到。所以这里做成"粘贴自己后台的导出数据"。
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import db, engine
from app.core.context import current_user, log_activity

router = APIRouter()


class MetricIn(BaseModel):
    draft_id: int
    reads: int = 0
    clicks: int = 0
    orders: int = 0
    commission: float = 0


@router.post("/record")
def record(payload: MetricIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    if user_id is None:
        raise HTTPException(401, "请先登录")

    with db.get_conn() as conn:
        draft = conn.execute(
            "SELECT id, user_id FROM drafts WHERE id = ?", (payload.draft_id,)
        ).fetchone()
        if not draft:
            raise HTTPException(404, "稿件不存在")
        if draft["user_id"] != user_id:
            raise HTTPException(403, "这不是你的稿件")

        cur = conn.execute(
            "INSERT INTO metrics (draft_id, reads, clicks, orders, commission) "
            "VALUES (?, ?, ?, ?, ?)",
            (payload.draft_id, payload.reads, payload.clicks,
             payload.orders, payload.commission),
        )
        return {"ok": True, "metric_id": cur.lastrowid}


class BulkIn(BaseModel):
    text: str
    # 预览模式：只解析、不写库。前端先让用户确认，再真正保存。
    dry_run: bool = False
    # 覆盖哪一天的数据，默认今天。同一天重复录入会覆盖，不会累加。
    day: Optional[str] = None


def _resolve_day(day: Optional[str]) -> str:
    """校验并归一化日期。默认今天。"""
    if not day:
        return datetime.now().strftime("%Y-%m-%d")
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, f"日期格式不对：{day}，应该是 2026-12-05 这样")
    return day


@router.post("/bulk")
def bulk(payload: BulkIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """粘贴一批数据。行格式：标题,阅读,点击,订单,佣金。

    【幂等】同一天、同一篇稿子重复粘贴 = 覆盖那天的记录，不累加。
    否则用户手滑贴两次，佣金就翻倍，而且完全看不出来。

    【dry_run】只解析不写库，用来给用户看一眼"识别到了什么"。
    """
    if user_id is None:
        raise HTTPException(401, "请先登录后再录入数据")

    text = payload.text.strip()
    if not text:
        return {"ok": True, "inserted": 0, "rows": []}

    rows = engine.parse_diag_rows(text)
    if not rows:
        raise HTTPException(400, "一行都没解析出来，检查格式是不是 标题,阅读,点击,订单,佣金")

    day = _resolve_day(payload.day)

    # ---- 先纯计算，得到"会写成什么样"，预览和真写共用这段 ----
    prepared = []
    with db.get_conn() as conn:
        user = conn.execute(
            "SELECT tenant_id FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        tenant_id = user["tenant_id"] if user else 1

        for r in rows:
            title = (r.get("title") or "").strip()
            if not title:
                continue

            # 只在这个用户自己的稿件里找
            draft = conn.execute(
                "SELECT id, title FROM drafts WHERE title = ? AND user_id = ? LIMIT 1",
                (title, user_id),
            ).fetchone()

            existing = None
            if draft:
                # 看这天是否已经有记录
                existing = conn.execute(
                    "SELECT id, reads, clicks, orders, commission FROM metrics "
                    "WHERE draft_id = ? AND substr(recorded_at, 1, 10) = ? LIMIT 1",
                    (draft["id"], day),
                ).fetchone()

            prepared.append({
                "title": title,
                "draft_id": draft["id"] if draft else None,
                "is_new_draft": draft is None,
                "action": "update" if existing else "insert",
                "old": dict(existing) if existing else None,
                "new": {
                    "reads": int(r.get("views", 0)),
                    "clicks": int(r.get("clicks", 0)),
                    "orders": int(r.get("orders", 0)),
                    "commission": float(r.get("commission", 0)),
                },
            })

        if payload.dry_run:
            return {
                "ok": True, "dry_run": True, "day": day,
                "parsed": len(rows), "rows": prepared,
            }

        # ---- 真正写库 ----
        for p in prepared:
            draft_id = p["draft_id"]
            if draft_id is None:
                cur = conn.execute(
                    "INSERT INTO projects (tenant_id, user_id, product_name) VALUES (?, ?, ?)",
                    (tenant_id, user_id, p["title"]),
                )
                project_id = cur.lastrowid
                cur = conn.execute(
                    "INSERT INTO drafts (project_id, user_id, title, body) VALUES (?, ?, ?, '')",
                    (project_id, user_id, p["title"]),
                )
                draft_id = cur.lastrowid
                p["draft_id"] = draft_id

            n = p["new"]
            if p["action"] == "update" and p["old"]:
                conn.execute(
                    "UPDATE metrics SET reads = ?, clicks = ?, orders = ?, commission = ? "
                    "WHERE id = ?",
                    (n["reads"], n["clicks"], n["orders"], n["commission"], p["old"]["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO metrics (draft_id, reads, clicks, orders, commission, recorded_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (draft_id, n["reads"], n["clicks"], n["orders"], n["commission"],
                     day + " 12:00:00"),
                )

    inserted = sum(1 for p in prepared if p["action"] == "insert")
    updated = sum(1 for p in prepared if p["action"] == "update")
    log_activity(user_id, "stats", f"录入 {len(prepared)} 条（新增 {inserted}，覆盖 {updated}）")
    return {
        "ok": True, "day": day, "parsed": len(rows),
        "inserted": inserted, "updated": updated, "rows": prepared,
    }


@router.delete("/record/{metric_id}")
def delete_record(metric_id: int, user_id: Optional[int] = Depends(current_user)) -> dict:
    """删掉一条录错的记录。只能删自己的。"""
    if user_id is None:
        raise HTTPException(401, "请先登录")

    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT m.id FROM metrics m JOIN drafts d ON d.id = m.draft_id "
            "WHERE m.id = ? AND d.user_id = ?",
            (metric_id, user_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "记录不存在，或者不是你的")
        conn.execute("DELETE FROM metrics WHERE id = ?", (metric_id,))

    log_activity(user_id, "stats", f"删除记录 #{metric_id}")
    return {"ok": True}


@router.get("/list")
def list_metrics(user_id: Optional[int] = Depends(current_user), limit: int = 50) -> dict:
    """只返回当前用户自己的数据。"""
    if user_id is None:
        return {"items": []}

    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT m.id, d.title, m.reads, m.clicks, m.orders, m.commission,
                   m.recorded_at
            FROM metrics m
            JOIN drafts d ON d.id = m.draft_id
            WHERE d.user_id = ?
            ORDER BY m.recorded_at DESC LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
