"""③ 选品对接 —— 网页接口。

四维加权：需求匹配 40% + 佣金效率 25% + 热度 20% + 价格匹配 15%。
只返回过了门槛的商品（passed = true），按综合分排序。
"""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import select_llm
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
    }
