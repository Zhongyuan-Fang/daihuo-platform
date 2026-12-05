"""③ 选品决策 —— LLM 增强版 + 规则兜底。

为什么接 LLM：
选品不是简单的数字加权。用户搜"猫毛多怎么办"，一款佣金低但带宠物刷头的吸尘器可能反而更适合带。
LLM 的作用是把"搜索需求语义"和"商品供给"做匹配，给出有业务逻辑的推荐理由；
规则打分提供稳定的排序和兜底。

输出结构：
- 每个商品保留原有规则分（total、demand、comm、heat、price_fit、commission_est）。
- 新增 LLM 字段：llm_score、llm_reason、fit_audience、content_angle、risk_note。
- 综合排序 = 规则分 60% + LLM 分 40%（LLM 可用时）。
"""
from typing import Optional

from app.core import engine, llm


SYSTEM_PROMPT = """你是带货选品顾问。你会拿到三份信息：
1. 用户近期的搜索词（代表需求侧）
2. 可选商品清单（供给侧）
3. 目标受众和预算区间

请逐条评估每个商品是否值得带，并给出：
- llm_score: 0~100 的综合推荐分（越高越值得优先带）
- llm_reason: 一句话推荐理由，要具体，不能是"综合表现好"这种空话
- fit_audience: 最适合哪类人群
- content_angle: 建议拍什么内容来带这款商品
- risk_note: 带货时需要注意的合规/口碑风险，没有就写空字符串

输出必须是合法 JSON，格式：
{
  "items": [
    {
      "name": "商品名",
      "llm_score": 75,
      "llm_reason": "具体推荐理由",
      "fit_audience": "适合人群",
      "content_angle": "建议内容方向",
      "risk_note": "风险提醒或空字符串"
    }
  ]
}

判断原则：
- 需求匹配度优先：用户搜什么痛点，商品能不能解决。
- 受众匹配度：商品价格、功能是否适合目标人群。
- 预算匹配度：是否在预算区间内。
- 不只看佣金，也要看口碑风险。
- 不要输出解释，只输出 JSON。
"""


def _build_prompt(queries_text: str, products_text: str, audience: str, budget: str) -> str:
    lines = [
        f"目标受众：{audience}",
        f"预算区间：{budget}",
        "",
        "用户搜索词（每行一个）：",
    ]
    lines.extend(f"- {q.strip()}" for q in queries_text.splitlines() if q.strip())
    lines.extend(["", "可选商品清单（每行一个）："])
    lines.extend(f"- {p.strip()}" for p in products_text.splitlines() if p.strip())
    lines.append("\n请返回 JSON。")
    return "\n".join(lines)


def _normalize_llm_items(raw: list[dict], products: list[dict]) -> dict[str, dict]:
    """按商品名对齐 LLM 结果。"""
    out = {}
    names = {p["name"].strip(): True for p in products}
    for it in raw:
        if not isinstance(it, dict):
            continue
        name = (it.get("name") or "").strip()
        if name not in names:
            continue
        try:
            score = float(it.get("llm_score", 0))
        except (TypeError, ValueError):
            score = 50
        out[name] = {
            "llm_score": round(max(0, min(100, score)), 1),
            "llm_reason": (it.get("llm_reason") or "").strip() or "综合匹配度较高",
            "fit_audience": (it.get("fit_audience") or "").strip() or "—",
            "content_angle": (it.get("content_angle") or "").strip() or "—",
            "risk_note": (it.get("risk_note") or "").strip(),
            "source": "llm",
        }
    return out


def select(
    queries_text: str,
    products_text: str,
    audience: str = "大众消费者",
    budget: str = "0-99999",
    min_rate: float = 15,
) -> dict:
    """主入口：规则打分 + LLM 增强理由，失败退回纯规则。"""
    rule_results = engine.select_products(queries_text, products_text, audience, budget, min_rate)

    if not rule_results or not llm.is_configured():
        return {
            "results": rule_results,
            "passed": [r for r in rule_results if r.get("passed")],
            "failed": [r for r in rule_results if not r.get("passed")],
            "engine": "rule",
            "summary": _summary(rule_results),
        }

    try:
        raw = llm.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(queries_text, products_text, audience, budget)},
            ],
            temperature=0.4,
            max_tokens=2500,
        )
        llm_items = raw.get("items") if isinstance(raw, dict) else None
        by_name = _normalize_llm_items(llm_items or [], rule_results)
    except llm.LLMUnavailable:
        by_name = {}

    merged = []
    for r in rule_results:
        name = r["name"].strip()
        extra = by_name.get(name, {
            "llm_score": 60,
            "llm_reason": "按规则综合分排序",
            "fit_audience": "—",
            "content_angle": "—",
            "risk_note": "",
            "source": "rule",
        })

        rule_score = r.get("total", 0)  # 0~100
        llm_score = extra["llm_score"]
        if by_name:
            combined = round(rule_score * 0.6 + llm_score * 0.4, 1)
        else:
            combined = rule_score

        merged.append({
            **r,
            "total": combined,
            "llm_score": llm_score,
            "llm_reason": extra["llm_reason"],
            "fit_audience": extra["fit_audience"],
            "content_angle": extra["content_angle"],
            "risk_note": extra["risk_note"],
            "source": extra.get("source", "rule"),
        })

    merged.sort(key=lambda x: -x["total"])

    # 重新计算 passed（基于合并后的分数和原来的规则门槛）
    for r in merged:
        r["passed"] = r["rate"] >= min_rate / 100 and r.get("price_fit", 1) > 0.5 and not r.get("risk")

    return {
        "results": merged,
        "passed": [r for r in merged if r["passed"]],
        "failed": [r for r in merged if not r["passed"]],
        "engine": "llm" if by_name else "rule",
        "summary": _summary(merged),
        "notice": None if by_name else "AI 解读暂不可用，已切换为纯规则排序。",
    }


def _summary(results: list[dict]) -> str:
    passed = [r for r in results if r.get("passed")]
    if passed:
        return f"{len(passed)} 个商品过了门槛，首选「{passed[0]['name']}」"
    if results:
        return "没有商品过门槛，试着放宽佣金率或价格区间"
    return "没有可评估商品"
