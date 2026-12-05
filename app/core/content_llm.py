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

【最重要的一条：不许编造参数】
用户可能只给了一个商品名，没有给任何参数。这种情况下：
- 绝对禁止写出具体数值（吸力多少 Pa、续航多少分钟、重量多少 kg、容量多少 ml、噪音多少 dB 等）。
- 绝对禁止编造型号规格、配件清单、基站功能、刷头类型等你自己也不知道的细节。
- 绝对禁止猜测这个商品属于哪个品类下的哪个具体型号档次。如果把产品类别搞错了（比如把吸尘器当成扫地机器人写），整篇文章都是废的。
- 正确做法：改成"该看哪几个参数""这些参数分别怎么影响体验""到官方页面核对哪几项"这种**选购方法型**内容，而不是给出伪造的数字。
- 可以引用用户明确给出的参数（如果有）。用户没说的一律不写数字。
- 如果拿不准这个商品是什么，就围绕"怎么选、怎么避坑、哪类人适合/不适合"来写，不描述具体硬件。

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
    if not params.strip() and not competitors.strip():
        lines.append(
            "\n注意：用户没有提供任何参数和竞品信息。"
            "请不要编造任何具体数值或型号细节，"
            "请写成「怎么选、该看哪几项、哪类人适合/不适合」的选购方法型内容。"
        )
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
        "audience": audience or "大众消费者",
        "angle": angle or "清单推荐",
        "tone": engine.STYLE_MAP.get(persona, engine.STYLE_MAP["理性测评"])["tone"],
        "compliance": compliance,
        "engine": "llm",
    }


def _unverified_numbers(body: str, given: str) -> list[str]:
    """挑出正文里出现、但用户没提供过的参数型数值。

    这不是拦截，只是提醒：让用户知道哪些数字需要去官方页面核对。
    只看带单位的参数数字，避免把「3 个场景」「第 1 步」这种误报进来。
    """
    import re

    unit_pat = r"\d+(?:\.\d+)?\s*(?:AW|Pa|kPa|W|dB|L|ml|mL|kg|g|分钟|小时|mAh|Hz|℃)"
    found = re.findall(unit_pat, body or "")
    if not found:
        return []
    given_nums = set(re.findall(r"\d+(?:\.\d+)?", given or ""))
    out = []
    for f in found:
        num = re.match(r"\d+(?:\.\d+)?", f).group(0)
        if num not in given_nums and f not in out:
            out.append(f)
    return out[:8]


def _word_count(text: str) -> int:
    plain = __import__("re").sub(r"[#*|\-`\[\]]", "", text)
    return len(__import__("re").sub(r"\s", "", plain))


REWRITE_PROMPT = """你是一名合规改写编辑。下面这段带货文案里出现了平台禁用的极限词或违规宣称。
请在不改变原意、不损失信息量的前提下，把这些词替换成"可验证、有分寸"的表述，然后返回改写后的完整正文。

替换思路示例：
- "最好" → "同价位中表现较好"
- "第一" → "领先梯队"
- "顶级" → "较高水准"
- "绝对" → "基本"
- "100%" → "绝大多数情况下"
- "彻底" → "较好地"
- "根治/治疗/疗效" → 改为描述使用感受，不做功效承诺
- "全网最低" → "价格有竞争力"
- "零风险" → "风险较低"
- "国家级" → 删除或改为"符合国标"
- "永久" → "长期"
- "稳赚" → 删除

要求：
1. 只改必要的词，其他句子原样保留。
2. 保持 Markdown 结构、标题层级、表格不变。
3. 只返回改写后的正文，不要解释，不要 JSON，不要代码围栏。"""


def _auto_fix_compliance(body: str, max_rounds: int = 2) -> tuple[str, dict, int]:
    """命中极限词就自动重写，最多 max_rounds 轮。

    这样"一键生成"才是真的闭环——用户不需要自己回去改稿。
    返回 (正文, 最终合规结果, 改写轮数)。
    """
    compliance = engine.check_compliance(body)
    rounds = 0
    while not compliance["passed"] and rounds < max_rounds:
        hits = "、".join(w["word"] for w in compliance["warnings"])
        try:
            fixed = llm.chat(
                [
                    {"role": "system", "content": REWRITE_PROMPT},
                    {"role": "user", "content": f"命中的违禁词：{hits}\n\n原文：\n{body}"},
                ],
                temperature=0.2,
                max_tokens=2500,
            )
        except llm.LLMUnavailable:
            break
        fixed = (fixed or "").strip()
        if not fixed:
            break
        # 模型有时会加代码围栏，剥掉
        if fixed.startswith("```"):
            fixed = __import__("re").sub(r"^```[a-zA-Z]*\n?|\n?```$", "", fixed).strip()
        body = fixed
        compliance = engine.check_compliance(body)
        rounds += 1
        if compliance["passed"]:
            break
    return body, compliance, rounds


PARSE_PROMPT = """你是带货内容需求的解析器。用户会给一句自然语言指令，你要从中提取写作参数。

必须返回合法 JSON，不要 markdown 围栏，不要解释：
{
  "product": "商品名称，保留品牌和型号，如「石头H7 无线吸尘器」",
  "price": "价格或价位，如「2699元」「2000-3000元档」；没说就空字符串",
  "params": "商品参数，多行用 \\n 分隔；用户没给就空字符串",
  "competitors": "竞品信息，多行用 \\n 分隔；没提到就空字符串",
  "audience": "目标人群，如「有猫家庭」「学生党」；没提到就「大众消费者」",
  "persona": "必须是这四个之一：理性测评 / 亲和种草 / 专业拆解 / 犀利避坑",
  "angle": "内容角度，如「选购指南」「避坑指南」「多品牌横评」「场景解决方案」「清单推荐」"
}

人设判断规则：
- 出现「避坑」「别买」「劝退」「缺点」「值不值」→ 犀利避坑
- 出现「参数」「拆解」「原理」「技术」「参数表」→ 专业拆解
- 出现「种草」「分享」「推荐」「日常」→ 亲和种草
- 其余（测评/实测/客观/没明确说）→ 理性测评

注意：
1. 商品名要完整，不要丢掉型号里的数字（V15、H7、T20 这类）。
2. 不要编造用户没给的参数和价格。宁可为空，也不要瞎填。
3. 只输出 JSON。"""


def parse_instruction(text: str) -> dict:
    """把一句自然语言拆成写作参数。AI 优先，不可用时退回本地规则。"""
    from app.core import engine

    fallback = engine.parse_ask(text) if hasattr(engine, "parse_ask") else {}
    if not fallback:
        fallback = {"product": text[:20], "price": "", "audience": "大众消费者",
                    "persona": "理性测评", "angle": "清单推荐"}

    if not llm.is_configured():
        fallback["notice"] = "AI 未配置，已用本地规则解析。"
        return fallback

    try:
        raw = llm.chat_json(
            [
                {"role": "system", "content": PARSE_PROMPT},
                {"role": "user", "content": text},
            ],
            temperature=0.1,
            max_tokens=600,
        )
        if not isinstance(raw, dict):
            raise llm.LLMUnavailable("解析结果不是 JSON")
    except llm.LLMUnavailable:
        fallback["notice"] = "AI 解析暂不可用，已用本地规则解析。"
        return fallback

    persona = raw.get("persona")
    if persona not in engine.STYLE_MAP:
        persona = fallback["persona"]

    return {
        "product": (raw.get("product") or fallback["product"]).strip(),
        "price": (raw.get("price") or fallback["price"] or "").strip(),
        "params": (raw.get("params") or "").strip(),
        "competitors": (raw.get("competitors") or "").strip(),
        "audience": ((raw.get("audience") or fallback.get("audience") or "大众消费者")).strip(),
        "persona": persona,
        "angle": ((raw.get("angle") or fallback.get("angle") or "清单推荐")).strip(),
        "source": "llm",
        "notice": None,
    }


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
        result = _merge_with_fallback(
            raw, product, price, params, competitors, persona, audience, angle
        )
        # 合规自愈：命中极限词就自动重写，让"一键生成"真正能直接出稿
        if not result["compliance"]["passed"]:
            fixed_body, compliance, rounds = _auto_fix_compliance(result["body"])
            if rounds:
                result["body"] = fixed_body
                result["word_count"] = _word_count(fixed_body)
                result["compliance"] = compliance
                result["auto_fixed"] = rounds
                if compliance["passed"]:
                    result["notice"] = f"已自动改写 {rounds} 轮，消除极限词。"
                else:
                    result["notice"] = (
                        f"自动改写 {rounds} 轮后仍有 {len(compliance['warnings'])} 处需人工确认。"
                    )

        # 数据溯源提醒：正文里出现但用户没给过的参数，标记为待核对
        unverified = _unverified_numbers(result["body"], params)
        if unverified:
            result["unverified_numbers"] = unverified
            tip = "正文含未核实的参数：" + "、".join(unverified) + "，发布前请到官方页面核对。"
            result["notice"] = (result.get("notice") + " " + tip) if result.get("notice") else tip
        return result
    except llm.LLMUnavailable:
        result = engine.generate_content(product, price, params, competitors, persona, audience, angle)
        result["engine"] = "rule"
        result["notice"] = "AI 生成暂不可用，已切换为模板生成。"
        return result
