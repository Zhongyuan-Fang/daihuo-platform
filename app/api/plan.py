"""④ 整条带货方案 —— 从选题到成稿的一条龙。

为什么要有这个接口：
原来三个能力是三个孤立工具，用户得自己判断"先做什么、再做什么"。
mentor 的反馈是：不要展览技术模块，要给创作者一条完整的工作流。

这个接口做的就是那条工作流：
    搜索词
      → ① 判断选题值不值得写（带四维依据）
      → ② 挑出这个选题下最能卖的商品（带四维依据）
      → ③ 定出最终带货组合（主推 + 引流）
      → ④ 直接生成可发布的稿件

每一步都明确告诉创作者"这一步帮你省了什么"，
并且把中间判断依据一并返回，让结果可解释、可验证。
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import content_llm, engine, evidence, intent_llm, select_llm
from app.core.context import current_user, log_activity

router = APIRouter()


class PlanIn(BaseModel):
    query: str = ""
    products: str = ""
    audience: str = "大众消费者"
    budget: str = "0-99999"
    min_rate: float = 15
    persona: str = "理性测评"
    generate_content: bool = True


@router.get("/steps")
def steps() -> dict:
    """前端渲染流程图用。"""
    return {"steps": evidence.pipeline_steps()}


@router.post("/run")
def run_plan(payload: PlanIn,
             user_id: Optional[int] = Depends(current_user)) -> dict:
    query = (payload.query or "").strip()
    if not query:
        return {"ok": False, "error": "先说一个搜索词，比如：宠物毛多家里怎么清理"}

    stages: list[dict[str, Any]] = []

    # ---------- 第 1 步：这个选题值不值得写 ----------
    intent_out = intent_llm.analyze(query)
    top = intent_out["results"][0] if intent_out.get("results") else {}
    score = float(top.get("score") or 0)
    verdict = top.get("verdict") or evidence.intent_conclusion(score)["verdict"]
    advice = top.get("advice") or evidence.intent_conclusion(score)["advice"]

    worth = score >= 0.6
    stages.append({
        "order": 1,
        "key": "topic",
        "title": "判断选题值不值得写",
        "gain": "避免花 3 小时写一篇没人搜的稿子",
        "conclusion": f"{verdict}（{score:.2f}）",
        "detail": advice,
        "worth_doing": worth,
        "evidence": top.get("evidence") or [],
        "standard": intent_out.get("standard") or [],
        "category": top.get("category") or "未分类",
        "angle": top.get("angle") or "清单推荐",
    })

    # 选题都不值得做，就直接给出"别做"的结论，不硬凑后面的步骤
    if not worth:
        return {
            "ok": True,
            "query": query,
            "worth_doing": False,
            "stages": stages,
            "recommendation": (
                f"这个词的意向分只有 {score:.2f}，说明搜它的人还没打算买。"
                f"建议换个更接近购买的词，比如把「{query}」加一个使用场景或「哪个好」再试。"
            ),
            "products": [],
            "selected": [],
            "content": None,
        }

    # ---------- 第 2 步：挑出这个选题下最能卖的商品 ----------
    products_text = (payload.products or "").strip()
    selected: list[dict[str, Any]] = []
    has_products = bool(products_text)
    hot_rows: list[dict[str, Any]] = []

    if has_products:
        hot_rows = engine.parse_hot_products(products_text)
        if hot_rows:
            batch_max = max((r.get("sales") or 0) for r in hot_rows) or 1
            for r in hot_rows:
                r["evidence"] = evidence.hot_evidence(r, batch_max)
                r["verdict_text"] = evidence.hot_verdict(r)
            hot_rows.sort(key=lambda r: r["heat"], reverse=True)

            stages.append({
                "order": 2,
                "key": "products",
                "title": "挑出最能卖的商品",
                "gain": "不用自己一个个比价、算佣金",
                "conclusion": "",
                "detail": "按销量、佣金、价格带、合规四项打分，再叠加与你选题的需求匹配度做最终排序。",
                "evidence": hot_rows[0]["evidence"],
                "standard": [
                    {"label": m["label"], "weight": m["weight"], "desc": m["desc"]}
                    for m in evidence.HOT_WEIGHTS.values()
                ],
                "candidates": hot_rows,
            })

            # ---------- 第 3 步：定最终带货组合 ----------
            sel_out = select_llm.select(
                query, products_text, payload.audience,
                payload.budget, payload.min_rate,
            )
            rows = sel_out.get("results", [])
            for r in rows:
                r["evidence"] = evidence.select_evidence(
                    r, payload.budget, payload.min_rate)
                if r.get("passed"):
                    r["verdict_text"] = f"建议主推（综合分 {r['total']:.0f}）"
                    r["why"] = r.get("llm_reason") or r.get("reason") or ""
                else:
                    r["verdict_text"] = "淘汰"
                    r["why"] = r.get("reason") or ""

            passed = [r for r in rows if r.get("passed")]
            selected = passed[:3] if passed else []
            combo = _combo_logic(selected, rows, payload)

            # 第 2 步的"首选"必须与第 3 步的主推一致，
            # 否则用户会看到"前面说A最好、后面却主推B"。
            top_name = selected[0]["name"] if selected else ""
            stages[-1]["conclusion"] = (
                f"评估了 {len(hot_rows)} 个商品，结合你的选题首选「{top_name}」"
                if top_name else f"评估了 {len(hot_rows)} 个商品，暂无商品过门槛")

            stages.append({
                "order": 3,
                "key": "combo",
                "title": "定下最终带货组合",
                "gain": "知道主推哪个、哪个负责引流",
                "conclusion": (f"入选 {len(selected)} 个"
                               if selected else "没有商品过门槛"),
                "detail": combo["summary"],
                "combo": combo,
                "evidence": selected[0]["evidence"] if selected else [],
                "standard": [
                    {"label": m["label"], "weight": m["weight"], "desc": m["desc"]}
                    for m in evidence.SELECT_WEIGHTS.values()
                ],
                "gate": {"min_rate": payload.min_rate,
                         "budget": payload.budget,
                         "audience": payload.audience},
                "all": rows,
            })
    else:
        stages.append({
            "order": 2,
            "key": "products",
            "title": "挑出最能卖的商品",
            "gain": "不用自己一个个比价、算佣金",
            "conclusion": "还没填商品清单",
            "detail": "贴上你手上有的商品（名称、价格、月销、佣金率），AI 才能帮你筛。",
            "skipped": True,
            "evidence": [],
            "standard": [],
        })

    # ---------- 第 4 步：生成可发布的稿件 ----------
    content = None
    if payload.generate_content and selected:
        main = selected[0]
        params_lines = []
        if main.get("selling"):
            params_lines.append(f"核心卖点:{main['selling']}")
        if main.get("price"):
            params_lines.append(f"价格:{int(main['price'])}")
        if main.get("commission_est"):
            params_lines.append(f"月佣金估算:{int(main['commission_est'])}")

        competitors = "\n".join(
            f"{r['name']} ¥{int(r['price'])}" for r in selected[1:]
            if r.get("price")
        )

        result = content_llm.generate(
            main["name"],
            str(int(main["price"])) if main.get("price") else "",
            "\n".join(params_lines),
            competitors,
            payload.persona if payload.persona in engine.STYLE_MAP else "理性测评",
            payload.audience,
            main.get("content_angle") or top.get("angle") or "清单推荐",
        )
        content = {
            "product": main["name"],
            "result": result,
            "compliance_passed": (result.get("compliance") or {}).get("passed", True),
            "auto_fixed": result.get("auto_fixed", 0),
        }
        stages.append({
            "order": 4,
            "key": "content",
            "title": "生成可直接发布的稿件",
            "gain": "省掉从空白文档开始写的半天",
            "conclusion": f"已生成 {result.get('word_count', 0)} 字，主推「{main['name']}」",
            "detail": "底稿已按合规规则自检过极限词，发布前建议按你的人设口语化一遍。",
        })
    elif payload.generate_content:
        stages.append({
            "order": 4,
            "key": "content",
            "title": "生成可直接发布的稿件",
            "gain": "省掉从空白文档开始写的半天",
            "conclusion": "缺少可选商品，暂时无法生成",
            "detail": "先在上面填一批候选商品，选定主推款后就能直出稿子。",
            "skipped": True,
        })

    log_activity(user_id, "plan", f"{query} · {len(selected)} 个入选")

    return {
        "ok": True,
        "query": query,
        "worth_doing": True,
        "topic_score": score,
        "stages": stages,
        "recommendation": _recommendation(top, selected),
        "products": next((s.get("candidates") for s in stages
                          if s["key"] == "products"), []) or [],
        "selected": selected,
        "content": content,
    }


def _combo_logic(selected: list[dict], all_rows: list[dict],
                 payload: PlanIn) -> dict[str, Any]:
    """说明"为什么是这几个"——价格带覆盖、主推/引流分工。"""
    if not selected:
        return {
            "summary": "没有商品同时满足佣金、价格和合规门槛",
            "roles": [],
            "coverage": "",
            "suggestion": "放宽佣金门槛或扩大价格区间后再试",
        }

    prices = [float(r.get("price") or 0) for r in selected if r.get("price")]
    roles = []
    for i, r in enumerate(selected):
        if i == 0:
            role = "主推：综合分最高，负责成交"
        elif r.get("rate", 0) >= (selected[0].get("rate") or 0):
            role = "引流：佣金更高，适合放前面做钩子"
        elif price_of(r) < min(prices or [0]):
            role = "引流：低客单，降低决策门槛"
        else:
            role = "补充：覆盖不同预算的读者"
        roles.append({
            "name": r["name"],
            "role": role,
            "price": r.get("price"),
            "total": r.get("total"),
        })
    coverage = ""
    if len(prices) >= 2:
        coverage = f"价格覆盖 ¥{min(prices):.0f} - ¥{max(prices):.0f}"
    elif prices:
        coverage = f"集中在 ¥{prices[0]:.0f} 单一价位"

    dropped = [r["name"] for r in all_rows if not r.get("passed")][:3]

    return {
        "summary": (f"{len(selected)} 个入选，{coverage}；"
                    f"主推「{selected[0]['name']}」"),
        "roles": roles,
        "coverage": coverage,
        "dropped": dropped,
        "suggestion": ("建议正文里主推 1 个 + 备选 1 个，"
                       "超过 3 个会让读者选择困难"),
    }


def price_of(r: dict) -> float:
    return float(r.get("price") or 0)


def _recommendation(top: dict, selected: list[dict]) -> str:
    if not selected:
        return (f"这个选题值得写（{top.get('verdict', '')}），"
                f"但还缺可带的商品，先补商品清单。")
    main = selected[0]
    return (f"先写「{main['name']}」的测评，角度用"
            f"「{top.get('angle') or '场景解决方案'}」，"
            f"正文里带 2-3 个价位选项。")
