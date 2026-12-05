"""① 搜索电商意向识别 —— 网页接口。

前端传一堆搜索词（换行分隔），返回每个词的意向判断。
优先走 LLM 语义判断，不可用时自动退回本地规则引擎。
"""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import intent_llm, llm
from app.core.context import current_user, log_activity

router = APIRouter()


class IntentIn(BaseModel):
    queries: str = Field(..., description="每行一个搜索词")


@router.get("/status")
def status() -> dict:
    """前端可以用来提示"AI 是否已就绪"。"""
    return {
        "llm_ready": llm.is_configured(),
        "engine": "llm" if llm.is_configured() else "rule",
    }


@router.post("/analyze")
def analyze(payload: IntentIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    out = intent_llm.analyze(payload.queries)

    if out["total"]:
        log_activity(
            user_id,
            "intent",
            f"{out['total']} 个词，{len(out['high_value'])} 个强意向（{out['engine']}）",
        )

    return out
