"""② 商品与热品打分 —— 网页接口。"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import db, engine, evidence, hot_llm
from app.core.context import current_user, log_activity

router = APIRouter()


class HotIn(BaseModel):
    products: str


@router.post("/hot")
def hot(payload: HotIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """批量打分。热度是批内归一化，最高者 100。

    每个商品都会带上四维依据（销量/佣金/价格带/合规），
    让"热度 87 分"不再是一个没有解释的数字。
    """
    text = payload.products.strip()
    if not text:
        return {"results": [], "summary": "没有输入商品"}

    results = engine.parse_hot_products(text)
    if not results:
        return {"results": [], "summary": "没有解析出商品，检查格式"}

    batch_max_sales = max((r.get("sales") or 0) for r in results) or 1

    for r in results:
        r["evidence"] = evidence.hot_evidence(r, batch_max_sales)
        r["verdict"] = evidence.hot_verdict(r)

    results.sort(key=lambda r: r["heat"], reverse=True)

    risky = [r for r in results if r.get("risk")]
    log_activity(user_id, "hot", f"{len(results)} 个商品，{len(risky)} 个有风险")

    return {
        "results": results,
        "total": len(results),
        "risky_count": len(risky),
        "summary": (
            f"共 {len(results)} 个商品，{len(risky)} 个有合规风险，建议谨慎"
            if risky
            else f"共 {len(results)} 个商品，未发现合规风险"
        ),
        "standard": [
            {"label": m["label"], "weight": m["weight"], "desc": m["desc"]}
            for m in evidence.HOT_WEIGHTS.values()
        ],
    }


class HotSuggestIn(BaseModel):
    seed: str


@router.post("/hot-suggest")
def hot_suggest(payload: HotSuggestIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """根据种子词抓取近期热搜索需求，并用 LLM 解读内容价值。"""
    seed = payload.seed.strip()
    if not seed:
        raise HTTPException(400, "请输入种子词")

    out = hot_llm.analyze(seed)
    log_activity(user_id, "hot-suggest", f"种子「{seed}」抓到 {out['total']} 个热词（{out['engine']}）")
    return out


class ProductIn(BaseModel):
    product_name: str
    price: Optional[float] = None
    audience: Optional[str] = None


@router.post("")
def create_product(payload: ProductIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """把商品存成一个项目，并绑定到当前用户。"""
    if user_id is None:
        raise HTTPException(401, "请先登录")

    with db.get_conn() as conn:
        user = conn.execute("SELECT tenant_id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(401, "用户不存在")

        cur = conn.execute(
            "INSERT INTO projects (tenant_id, user_id, product_name, price, audience) "
            "VALUES (?, ?, ?, ?, ?)",
            (user["tenant_id"], user_id, payload.product_name, payload.price, payload.audience),
        )
        return {"ok": True, "project_id": cur.lastrowid}


@router.get("/{project_id}")
def get_product(project_id: int) -> dict:
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(404, "项目不存在")
    return dict(row)
