"""④ 内容生成 + ⑤ 评论回复 —— 网页接口。

生成稿子时会自动存一份草稿，绑到当前用户，
这样后台的"内容明细"才能看到是谁生成的。

【目前不强制登录】
因为生成稿这件事不涉及隐私，没登录也能用。
但没登录的话，稿子不会入库，后台也统计不到。
这样设计是为了降低试用门槛——先让人体验到价值，再引导注册。
"""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import comment_llm, content_llm, db, engine
from app.core.context import current_user, log_activity

router = APIRouter()


class ContentIn(BaseModel):
    project_id: Optional[int] = None
    product: str
    price: str = ""
    params: str = ""
    competitors: str = ""
    persona: str = "理性测评"
    audience: str = "大众消费者"
    angle: str = "清单推荐"


@router.post("/generate")
def generate(payload: ContentIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    if payload.persona not in engine.STYLE_MAP:
        payload.persona = "理性测评"

    result = content_llm.generate(
        payload.product, payload.price, payload.params, payload.competitors,
        payload.persona, payload.audience, payload.angle,
    )

    compliance = result.get("compliance", {})
    passed = compliance.get("passed", True)

    draft_id = None
    # 只有登录用户才入库，匿名用户直接返回结果
    if user_id is not None:
        with db.get_conn() as conn:
            user = conn.execute(
                "SELECT tenant_id FROM users WHERE id = ?", (user_id,)
            ).fetchone()

            project_id = payload.project_id
            if project_id is None:
                # 没指定项目就自动建一个
                cur = conn.execute(
                    "INSERT INTO projects (tenant_id, user_id, product_name, price, audience) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (user["tenant_id"] if user else 1, user_id,
                     payload.product, payload.price, payload.audience),
                )
                project_id = cur.lastrowid

            cur = conn.execute(
                "INSERT INTO drafts (project_id, user_id, title, body, persona, risk) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (project_id, user_id, result.get("title", ""),
                 result.get("body", ""), payload.persona, str(compliance)),
            )
            draft_id = cur.lastrowid

    log_activity(user_id, "content", f"{payload.product} · {payload.persona}")

    return {
        "result": result,
        "compliance_passed": passed,
        "draft_id": draft_id,
        "warning": (
            None if passed
            else "⚠️ 自动改写后仍有极限词，发布前请人工确认。看 compliance.warnings"
        ),
        "notice": result.get("notice"),
        "auto_fixed": result.get("auto_fixed", 0),
    }


@router.get("/personas")
def personas() -> dict:
    """可选的写作人设。前端用来渲染下拉框。"""
    return {"personas": list(engine.STYLE_MAP.keys())}


class AskIn(BaseModel):
    text: str


@router.post("/ask")
def ask(payload: AskIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """一句话直出：自然语言 → 自动拆参数 → 生成完整带货内容。

    和 /generate 的区别：
    /generate 要求前端把商品、参数、人群都填好；
    /ask 允许用户只写一句「帮我给石头H7写篇有猫家庭的测评」，其余靠 AI 推断。
    """
    text = (payload.text or "").strip()
    if not text:
        return {"ok": False, "error": "请先说一句话，比如：帮石头H7写一篇有猫家庭的测评"}

    parsed = content_llm.parse_instruction(text)
    result = content_llm.generate(
        parsed["product"], parsed.get("price", ""), parsed.get("params", ""),
        parsed.get("competitors", ""), parsed.get("persona", "理性测评"),
        parsed.get("audience", "大众消费者"), parsed.get("angle", "清单推荐"),
    )
    compliance = result.get("compliance", {})

    # 保证返回结构稳定：如果模型没回传，用解析出的值兜底
    result["audience"] = result.get("audience") or parsed.get("audience", "大众消费者")
    result["angle"] = result.get("angle") or parsed.get("angle", "清单推荐")

    log_activity(user_id, "content", f"{parsed['product']} · 一句话直出")

    return {
        "ok": True,
        "parsed": parsed,
        "result": result,
        "compliance_passed": compliance.get("passed", True),
        "auto_fixed": result.get("auto_fixed", 0),
        "notice": parsed.get("notice") or result.get("notice"),
    }


class CommentIn(BaseModel):
    comments: str
    product: str = "这款"
    price: str = ""


@router.post("/comment")
def comment(payload: CommentIn, user_id: Optional[int] = Depends(current_user)) -> dict:
    """⑤ 评论区导购。贴一批评论，返回意图分类 + 可直接用的回复话术。"""
    text = payload.comments.strip()
    if not text:
        return {"total": 0, "reply_needed": 0, "escalate": 0, "hot_leads": 0,
                "by_intent": {}, "results": [], "engine": "rule", "notice": None}

    result = comment_llm.analyze(text, payload.product, payload.price)

    log_activity(
        user_id, "comment",
        f"{result['total']} 条，{result['reply_needed']} 条需回复（{result['engine']}）",
    )
    return result
