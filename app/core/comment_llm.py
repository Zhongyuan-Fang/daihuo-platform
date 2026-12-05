"""⑤ 评论区导购助手 —— LLM 版 + 规则兜底。

为什么需要 LLM：
评论区的真实难点不是"分类"，而是"识别话里没说出口的意思"。
比如「我家猫毛特别多能用吗」——规则只能匹配到"猫"，LLM 能看出这是
"场景适配 + 准购买"，而且回复应该给到他关心的"猫毛缠绕刷头"这个点。

输出结构（每条评论）：
    comment    原始评论
    intent     意图分类
    sentiment  情绪（positive / neutral / negative）
    buy_signal 购买信号强度 0~1
    reply      建议回复（可直接复制）
    escalate   是否转人工
    note       判断理由 / 内部备注

同时做批量聚合：by_intent 分布、需回复数、转人工数、可转化线索数。
"""
from typing import Optional

from app.core import engine, llm

# 意图枚举固定下来，方便前端配色与统计
INTENTS = [
    "询价", "求链接", "求对比", "场景适配", "问规格",
    "售后咨询", "已购买", "负面情绪", "无购买意向", "泛咨询",
]

SYSTEM_PROMPT = """你是短视频/直播评论区的导购助手。你的工作是从一堆评论里挑出"值得回复"的，并写出能让用户下单或继续互动的话。

判断原则：
1. 购买信号强的优先回：问价格、问链接、问对比、问"我这种情况能不能用"。
2. 纯情绪发泄（骂人、说智商税）不要硬推，安抚 + 转人工。
3. 无购买意向（"路过""哈哈""mark"）不要回，避免刷屏。
4. 已下单的要给"到手注意事项"，这是在积累复购口碑。
5. 回复要口语化、像真人，不超过 80 字，不要像客服模板。
6. 绝对不要承诺"最低价""保证""绝对"，不要编造不存在的优惠。

输出必须是合法 JSON（不要围栏、不要解释），格式：
{
  "results": [
    {
      "comment": "原评论",
      "intent": "从这些里选一个：询价/求链接/求对比/场景适配/问规格/售后咨询/已购买/负面情绪/无购买意向/泛咨询",
      "sentiment": "positive / neutral / negative",
      "buy_signal": 0.0 到 1.0 的小数,
      "reply": "建议回复，没有购买意向或纯负面的情况给空字符串",
      "escalate": true / false,
      "note": "一句话说明为什么这么判断"
    }
  ]
}
"""


def _build_prompt(comments: list[str], product: str, price: str) -> str:
    head = f"商品：{product}"
    if price:
        head += f"，价格/活动：{price}"
    body = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(comments))
    return f"{head}\n\n下面 {len(comments)} 条评论，请逐条分析并返回 JSON：\n{body}"


def _normalize_item(raw: dict, fallback: dict) -> dict:
    """把模型返回的单条结果规整成稳定结构，缺字段用规则结果补。"""
    intent = raw.get("intent") if raw.get("intent") in INTENTS else fallback["intent"]
    try:
        signal = float(raw.get("buy_signal", 0))
    except (TypeError, ValueError):
        signal = 0.0
    signal = max(0.0, min(1.0, signal))

    sentiment = raw.get("sentiment")
    if sentiment not in ("positive", "neutral", "negative"):
        sentiment = "negative" if intent == "负面情绪" else "neutral"

    return {
        "comment": fallback["comment"],
        "intent": intent,
        "sentiment": sentiment,
        "buy_signal": round(signal, 2),
        "reply": (raw.get("reply") or "").strip() or fallback["reply"],
        "escalate": bool(raw.get("escalate", fallback["escalate"])),
        "note": (raw.get("note") or "").strip() or fallback["note"],
        "source": "llm",
    }


def analyze(comments_text: str, product: str = "这款", price: str = "") -> dict:
    """主入口：优先 LLM，失败退回规则。"""
    items = [s.strip() for s in comments_text.split("\n") if s.strip()]
    if not items:
        return {"total": 0, "reply_needed": 0, "escalate": 0,
                "hot_leads": 0, "by_intent": {}, "results": [], "engine": "rule"}

    # 规则结果永远先算，用于兜底 + 字段补全
    rule_map = {r["comment"]: r for r in engine.batch_comments(
        "\n".join(items), product, price)["results"]}

    results: list[dict] = []
    used_llm = False

    if llm.is_configured():
        try:
            raw = llm.chat_json(
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": _build_prompt(items, product, price)},
                ],
                temperature=0.4,
                max_tokens=3000,
            )
            llm_items = raw.get("results") if isinstance(raw, dict) else raw
            if isinstance(llm_items, list) and llm_items:
                # 按顺序对齐：模型理论上按序返回，但保险起见用评论原文匹配
                by_comment = {}
                for it in llm_items:
                    if isinstance(it, dict) and it.get("comment"):
                        by_comment[it["comment"].strip()] = it

                for c in items:
                    fb = rule_map.get(c) or {
                        "comment": c, "intent": "泛咨询", "reply": "",
                        "escalate": False, "note": "",
                    }
                    hit = by_comment.get(c)
                    if hit is None:
                        # 模型漏了这条（可能被合并），按顺序补
                        idx = items.index(c)
                        hit = llm_items[idx] if idx < len(llm_items) else {}
                    results.append(_normalize_item(hit, fb))
                used_llm = True
        except llm.LLMUnavailable:
            pass

    if not used_llm:
        for c in items:
            fb = rule_map.get(c) or {
                "comment": c, "intent": "泛咨询", "reply": "", "escalate": False, "note": "",
            }
            results.append({
                "comment": fb["comment"],
                "intent": fb["intent"],
                "sentiment": "negative" if fb["intent"] == "负面情绪" else "neutral",
                "buy_signal": _rule_signal(fb["intent"]),
                "reply": fb["reply"],
                "escalate": fb["escalate"],
                "note": fb["note"],
                "source": "rule",
            })

    by_intent: dict[str, int] = {}
    for r in results:
        by_intent[r["intent"]] = by_intent.get(r["intent"], 0) + 1

    return {
        "total": len(results),
        "reply_needed": sum(1 for r in results if r["reply"]),
        "escalate": sum(1 for r in results if r["escalate"]),
        "hot_leads": sum(1 for r in results if r["buy_signal"] >= 0.6 and r["reply"]),
        "by_intent": by_intent,
        "results": results,
        "engine": "llm" if used_llm else "rule",
        "notice": None if used_llm else "AI 暂不可用，已切换为规则识别。",
    }


def _rule_signal(intent: str) -> float:
    return {
        "求链接": 0.9, "询价": 0.85, "场景适配": 0.7, "求对比": 0.65,
        "问规格": 0.6, "已购买": 0.5, "售后咨询": 0.3, "泛咨询": 0.2,
        "负面情绪": 0.1, "无购买意向": 0.0,
    }.get(intent, 0.2)
