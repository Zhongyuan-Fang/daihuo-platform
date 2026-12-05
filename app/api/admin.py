"""管理员后台 —— 你自己看的那个链接。

和创作者端的区别：
- 创作者端：只看自己的数据
- 这里：看所有用户的数据，能下钻到具体人

登录方式是固定密码（不做用户体系，因为只有你一个人用）。
密码从环境变量 ADMIN_PASSWORD 读，没设就用默认值。
"""

import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.core import db, diagnose_llm, engine

router = APIRouter()

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin2026")


class LoginIn(BaseModel):
    password: str


@router.post("/login")
def login(payload: LoginIn) -> dict:
    if payload.password != ADMIN_PASSWORD:
        raise HTTPException(401, "密码不对")
    # 简单 token：就是密码本身。够用，因为只有你一个人知道。
    # 真要更安全可以换成 JWT，但那是另一个量级的工作。
    return {"ok": True, "token": ADMIN_PASSWORD}


def require_admin(x_admin_token: str = Header(default="")) -> None:
    """校验管理员身份。前端把 token 放在 X-Admin-Token 头里。"""
    if x_admin_token != ADMIN_PASSWORD:
        raise HTTPException(401, "需要管理员登录")


@router.get("/overview", dependencies=[Depends(require_admin)])
def overview() -> dict:
    """整个生意的总览。"""
    with db.get_conn() as conn:
        users = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        projects = conn.execute("SELECT COUNT(*) AS n FROM projects").fetchone()["n"]
        drafts = conn.execute("SELECT COUNT(*) AS n FROM drafts").fetchone()["n"]

        agg = conn.execute(
            "SELECT COALESCE(SUM(reads),0) AS reads, COALESCE(SUM(clicks),0) AS clicks, "
            "COALESCE(SUM(orders),0) AS orders, COALESCE(SUM(commission),0) AS commission "
            "FROM metrics"
        ).fetchone()

        # 各功能使用次数——告诉你用户最爱用什么
        usage = conn.execute(
            "SELECT capability, COUNT(*) AS n FROM activity_log "
            "GROUP BY capability ORDER BY n DESC"
        ).fetchall()

    reads, clicks, orders = agg["reads"], agg["clicks"], agg["orders"]

    return {
        "counts": {"users": users, "projects": projects, "drafts": drafts},
        "totals": {
            "reads": reads, "clicks": clicks, "orders": orders,
            "commission": round(agg["commission"], 2),
        },
        "rates": {
            "ctr": round(clicks / reads * 100, 2) if reads else 0,
            "cvr": round(orders / clicks * 100, 2) if clicks else 0,
        },
        "usage": [dict(r) for r in usage],
    }


@router.get("/users", dependencies=[Depends(require_admin)])
def users() -> dict:
    """每个用户用了多少、产出多少。

    ⚠️ 这里用子查询而不是 JOIN。
    如果写成 JOIN projects + JOIN drafts + JOIN metrics，
    一个用户有多篇稿子时，metrics 会被重复累加（佣金翻几倍）。
    子查询每个指标独立算一次，不会串。
    """
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.phone, u.display_name, u.created_at,
                   (SELECT COUNT(*) FROM projects p WHERE p.user_id = u.id) AS project_count,
                   (SELECT COUNT(*) FROM drafts d WHERE d.user_id = u.id)   AS draft_count,
                   (SELECT COALESCE(SUM(m.commission), 0)
                      FROM metrics m JOIN drafts d2 ON d2.id = m.draft_id
                     WHERE d2.user_id = u.id)                                AS commission
            FROM users u
            ORDER BY commission DESC, u.id ASC
            """
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/contents", dependencies=[Depends(require_admin)])
def contents(limit: int = 100) -> dict:
    """所有用户生成的内容明细。这是你要看的"内容明细"。"""
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.title, d.persona, d.created_at,
                   u.display_name, u.phone,
                   m.reads, m.clicks, m.orders, m.commission
            FROM drafts d
            LEFT JOIN users u    ON u.id = d.user_id
            LEFT JOIN metrics m  ON m.draft_id = d.id
            ORDER BY d.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/activity", dependencies=[Depends(require_admin)])
def activity(limit: int = 100) -> dict:
    """操作流水：谁在什么时候用了什么功能。"""
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT a.id, a.capability, a.summary, a.created_at,
                   u.display_name, u.phone
            FROM activity_log a
            LEFT JOIN users u ON u.id = a.user_id
            ORDER BY a.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/diagnose", dependencies=[Depends(require_admin)])
def diagnose_all() -> dict:
    """把所有用户录入的数据汇总起来做归因诊断。

    这是"我的生意哪里有问题"级别的诊断，不是单个用户视角。
    """
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT d.title, m.reads, m.clicks, m.orders, m.commission
            FROM metrics m JOIN drafts d ON d.id = m.draft_id
            ORDER BY m.recorded_at DESC LIMIT 200
            """
        ).fetchall()

    if not rows:
        return {"ready": False, "message": "还没有任何用户录入数据"}

    lines = [
        f"{r['title']},{r['reads']},{r['clicks']},{r['orders']},{r['commission']}"
        for r in rows
    ]
    return {"ready": True, "result": diagnose_llm.diagnose("\n".join(lines)), "row_count": len(rows)}
