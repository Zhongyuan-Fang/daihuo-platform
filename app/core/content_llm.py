"""④ 理性带货内容生成 —— LLM 版 + 模板兜底。

为什么单独一个模块：
- 内容生成是最能体现 LLM 价值的技能，必须接模型。
- 原 engine.generate_content 是模板生成，作为 LLM 不可用时的兜底。
- 这里负责 prompt 工程、结构化解耦、合规二次校验。
"""
from typing import Optional

from app.core import engine, llm


SYSTEM_PROMPT = """你是一名理性带货内容顾问。你的任务是根据用户提供的商品信息，生成一篇"克制、有数据感、不夸大"的带货长文。

写作原则：
1. 不吹捧、不贬低竞品、不使用极限词（如"最好""第一""绝对""全网最低""100%""根治""疗效""零风险"等）。
2. 先说结论：适合谁、不适合谁、核心选购逻辑。
3. 给出具体参数解读，让读者知道每个参数对他意味着什么。
4. 列出真实优缺点，缺点不能敷衍。
5. 指出"不适合谁买"，避免盲目种草。
6. 如有竞品信息，做客观对比，不拉踩。
7. 文章用 Markdown 格式。

输出必须是合法 JSON，格式如下（不要 markdown 围栏，不要解释）：
{
  "title": "主标题（30 字以内，吸引人但不夸大）",
  "candidates": ["标题候选2", "标题候选3"],
  "body": "markdown 正文",
  "tags": ["标签1", "标签2"],
  "outline": ["章节1", "章节2"],
  "pros": ["优点1", "优点2"],
  "cons": ["缺点1", "缺点2"],
  "not_for": ["不适合人群1", "不适合人群2"],
  "summary": "50 字以内的一句话总结"
}
"""


def _build_user_prompt(
    product: str,
    price: str = "",
    params: str = "",
    competitors: str = "",
    persona: str = "理性测评",
    audience: str = "大众消费者",
    angle: str = "清单推荐",
) -> str:
    lines = [
        f"商品名称：{product}",
        f"目标受众：{audience}",
        f"写作人设：{persona}",
        f"内容角度：{angle}",
    ]
    if price:
        lines.append(f"价格/预算档位：{price}")
    if params.strip():
        lines.append("商品参数：")
        lines.extend(f"- {p.strip()}" for p in params.splitlines() if p.strip())
    if competitors.strip():
        lines.append("竞品信息：")
        lines.extend(f"- {c.strip()}" for c in competitors.splitlines() if c.strip())
    lines.append("\n请生成一篇理性带货长文，并只返回 JSON。")
    return "\n".join(lines)


def _merge_with_fallback(
    llm_result: dict,
    product: str,
    price: str,
    params: str,
    competitors: str,
    persona: str,
    audience: str,
    angle: str,
) -> dict:
    """如果 LLM 返回缺字段，用模板兜底补全，保证前端拿到稳定结构。"""
    fallback = engine.generate_content(product, price, params, competitors, persona, audience, angle)

    body = (llm_result.get("body") or fallback["body"]).strip()
    if not body:
        body = fallback["body"]

    # 用本地规则做二次合规校验（模型自检可能漏）
    compliance = engine.check_compliance(body)

    return {
        "title": llm_result.get("title") or fallback["title"],
        "candidates": llm_result.get("candidates") or fallback["candidates"],
        "body": body,
        "word_count": _word_count(body),
        "tags": llm_result.get("tags") or fallback["tags"],
        "outline": llm_result.get("outline") or fallback["outline"],
        "pros": llm_result.get("pros") or fallback.get("pros", []),
        "cons": llm_result.get("cons") or fallback.get("cons", []),
        "not_for": llm_result.get("not_for") or fallback.get("not_for", []),
        "summary": llm_result.get("summary") or fallback.get("summary", ""),
        "persona": persona,
        "tone": engine.STYLE_MAP.get(persona, engine.STYLE_MAP["理性测评"])["tone"],
        "compliance": compliance,
        "engine": "llm",
    }


def _word_count(text: str) -> int:
    plain = __import__("re").sub(r"[#*|\-`\[\]]", "", text)
    return len(__import__("re").sub(r"\s", "", plain))


def generate(
    product: str,
    price: str = "",
    params: str = "",
    competitors: str = "",
    persona: str = "理性测评",
    audience: str = "大众消费者",
    angle: str = "清单推荐",
) -> dict:
    """优先走 LLM 生成，失败则退回模板生成。"""
    if not llm.is_configured():
        result = engine.generate_content(product, price, params, competitors, persona, audience, angle)
        result["engine"] = "rule"
        return result

    try:
        raw = llm.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(
                    product, price, params, competitors, persona, audience, angle)},
            ],
            temperature=0.5,
            max_tokens=2500,
        )
        if not isinstance(raw, dict):
            raise llm.LLMUnavailable("模型返回不是 JSON 对象")
        return _merge_with_fallback(
            raw, product, price, params, competitors, persona, audience, angle
        )
    except llm.LLMUnavailable:
        result = engine.generate_content(product, price, params, competitors, persona, audience, angle)
        result["engine"] = "rule"
        result["notice"] = "AI 生成暂不可用，已切换为模板生成。"
        return result
