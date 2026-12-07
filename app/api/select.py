"""③ 选品对接 —— 网页接口。

四维加权：需求匹配 40% + 佣金效率 25% + 热度 20% + 价格匹配 15%。
只返回过了门槛的商品（passed = true），按综合分排序。
"""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import evidence, select_llm
from app.core.context import current_user, log_activity

router = APIRouter()


class SelectIn(BaseModel):
    queries: str
    products: str
    audience: str = "大众消费者"
    budget: str = "0-99999"
    min_rate: float = 15


@router.post("/run")
def run(payload: SelectIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    if not payload.queries.strip() or not payload.products.strip():
        return {"results": [], "summary": "搜索词和商品清单都要填"}

    results = select_llm.select(
        payload.queries, payload.products,
        payload.audience, payload.budget, payload.min_rate,
    )

    # 每个商品补四维依据 + 入选/淘汰的明确理由
    for r in results.get("results", []):
        r["evidence"] = evidence.select_evidence(
            r, payload.budget, payload.min_rate)
        if r.get("passed"):
            r["verdict"] = f"建议主推（综合分 {r['total']:.0f}）"
            r["why"] = r.get("llm_reason") or r.get("reason") or "综合匹配度较高"
        else:
            r["verdict"] = "已淘汰"
            r["why"] = r.get("reason") or "未达到门槛"

    passed = results.get("passed", [])
    log_activity(user_id, "select", f"{len(passed)}/{len(results.get('results', []))} 过门槛")
    failed = results.get("failed", [])

    return {
        "results": results["results"],
        "passed": passed,
        "failed": failed,
        "engine": results.get("engine", "rule"),
        "notice": results.get("notice"),
        "summary": results.get("summary", ""),
        "standard": [
            {"label": m["label"], "weight": m["weight"], "desc": m["desc"]}
            for m in evidence.SELECT_WEIGHTS.values()
        ],
        "gate": {
            "min_rate": payload.min_rate,
            "budget": payload.budget,
            "audience": payload.audience,
        },
    }
