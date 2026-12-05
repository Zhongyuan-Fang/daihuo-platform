"""⑥ 带货归因诊断 —— LLM 增强版 + 规则兜底。

为什么接 LLM：
规则引擎能算 CTR/CVR/健康分/问题清单，但"这些数据合起来意味着什么"需要 LLM 来总结。
我们希望给创作者/运营一句人话结论，比如：
"你整体点击转化不错，但 60% 内容没有出单，问题出在选题离购买决策太远。"

输入： metrics 行数据（标题,阅读,点击,订单,佣金）
输出： engine.diagnose 全部字段 + executive_summary + key_insights + engine
"""
from typing import Optional

from app.core import engine, llm


SYSTEM_PROMPT = """你是带货数据诊断顾问。你会拿到一组内容带货数据（标题、阅读、点击、订单、佣金），以及规则引擎已经算出的关键指标。

请根据这些数据，写一个 80 字以内的"执行摘要"和 2~4 条"关键洞察"。

要求：
- 摘要要一句人话，点出最大问题和机会。
- 关键洞察要具体，不能泛泛而谈；每条包含"问题/机会 + 原因 + 行动建议"。
- 用中文。
- 输出合法 JSON，格式：
{
  "executive_summary": "一句话总结",
  "key_insights": [
    "洞察1：具体问题 + 原因 + 建议",
    "洞察2：..."
  ]
}

不要解释，只输出 JSON。
"""


def _build_prompt(data: dict) -> str:
    agg = data.get("agg", {})
    lines = [
        "规则引擎已计算的指标：",
        f"- 总阅读：{agg.get('views', 0)}",
        f"- 总点击：{agg.get('clicks', 0)}",
        f"- 总订单：{agg.get('orders', 0)}",
        f"- 总佣金：{agg.get('commission', 0)}",
        f"- CTR：{data.get('ctr', 0):.2%}",
        f"- CVR：{data.get('cvr', 0):.2%}",
        f"- 单均佣金：{data.get('aov', 0):.1f} 元",
        f"- 综合健康分：{data.get('score', 0)}",
        f"- 主要瓶颈：{data.get('bottleneck', '无')}",
        "",
        "问题清单：",
    ]
    for p in data.get("problems", []):
        lines.append(f"- {p.get('problem')}（{p.get('metric')}）")
    lines.append("")
    lines.append("优化建议：")
    for s in data.get("suggestions", []):
        lines.append(f"- {s.get('action')}（{s.get('reason')}）")
    lines.append("\n请返回 JSON。")
    return "\n".join(lines)


def diagnose(raw_rows: str) -> dict:
    """主入口：规则计算 + LLM 总结。"""
    rule_result = engine.diagnose(raw_rows)

    # 不足一条数据时直接返回规则结果
    if rule_result.get("empty") or not llm.is_configured():
        rule_result["executive_summary"] = "数据量不足，无法生成洞察。"
        rule_result["key_insights"] = []
        rule_result["engine"] = "rule"
        return rule_result

    try:
        raw = llm.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(rule_result)},
            ],
            temperature=0.4,
            max_tokens=1200,
        )
        rule_result["executive_summary"] = (raw.get("executive_summary") or "当前数据暂未发现显著问题，建议持续观测。").strip()
        rule_result["key_insights"] = raw.get("key_insights") or []
        rule_result["engine"] = "llm"
    except llm.LLMUnavailable:
        rule_result["executive_summary"] = "AI 总结暂不可用，以下是规则分析结果。"
        rule_result["key_insights"] = []
        rule_result["engine"] = "rule"
        rule_result["notice"] = "AI 洞察暂不可用，已展示规则分析。"

    return rule_result
