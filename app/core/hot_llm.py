"""② 电商热品/热需求抓取 —— LLM 增强版。

数据来源：
- 淘宝搜索建议（https://suggest.taobao.com/sug?code=utf-8&q=<keyword>）
  公开、无需登录、返回 JSON，缺点是只有关键词和热度等级，没有销量/GMV。

因此策略从"抓取热品"退化为"抓取热需求"：
1. 用种子词拿到一批相关搜索热词。
2. 用 LLM 判断这些词的电商购买意图强度、品类归属、内容切入点。
3. 输出一个"热需求榜单"，告诉创作者现在该围绕哪些需求做内容。

这样回避了商品详情页的反爬和登录墙，同时仍然能回答"现在电商什么好卖"。
"""
import json
from typing import Optional
from urllib import parse

import httpx

from app.core import llm


SUGGEST_URL = "https://suggest.taobao.com/sug"


def fetch_suggestions(seed: str, timeout: float = 10) -> list[str]:
    """调淘宝 suggest，拿到与 seed 相关的搜索热词。"""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(
                SUGGEST_URL,
                params={"code": "utf-8", "q": seed},
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Referer": "https://s.taobao.com/",
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        raise RuntimeError(f"抓取热词失败：{e}")

    result = data.get("result") if isinstance(data, dict) else data
    if not isinstance(result, list):
        return []

    # 返回 [热词, 热度等级] 列表，按热度排
    items = []
    for row in result:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            items.append((str(row[0]).strip(), str(row[1]).strip()))
    # 按热度等级倒序，再按长度升序（越短的词越泛）
    items.sort(key=lambda x: (-int(x[1]) if x[1].isdigit() else 0, len(x[0])))
    return [q for q, _ in items]


SYSTEM_PROMPT = """你是电商内容选品助手。你会拿到一组淘宝搜索建议词，请逐个分析它们的"电商内容价值"。

判断维度：
1. purchase_intent（购买意向 0~1）：搜这个词的人离下单有多近？
2. content_angle（内容角度）：如果围绕这个词做短视频/笔记/测评，最应该讲什么？
3. category（品类）：属于什么一级品类？
4. trend（趋势）：近期需求特点，一句话。

输出必须是合法 JSON，格式：
{
  "items": [
    {
      "keyword": "原词",
      "purchase_intent": 0.0 到 1.0,
      "category": "一级品类",
      "content_angle": "建议拍摄/写作角度",
      "trend": "趋势一句话"
    }
  ]
}

注意：
- 不要输出任何解释，只输出 JSON。
- purchase_intent 要拉开差距：纯信息词 0.1，品牌对比词 0.7，场景痛点+求推荐 0.9。
- 如果某个词看起来是品牌正品/假货/高仿相关（如"xx 正品""xx 代购"），仍然正常打分但 trend 里提醒"注意合规"。
"""


def _build_prompt(seed: str, keywords: list[str]) -> str:
    body = "\n".join(f"{i + 1}. {k}" for i, k in enumerate(keywords))
    return f"种子词：{seed}\n\n搜索建议词：\n{body}\n\n请逐条分析，只返回 JSON。"


def analyze(seed: str, top_n: int = 15) -> dict:
    """主入口：抓热词 → LLM 解读 → 返回榜单。"""
    seed = seed.strip()
    if not seed:
        return {"seed": "", "total": 0, "items": [], "engine": "rule"}

    try:
        keywords = fetch_suggestions(seed)[:top_n * 2]
    except RuntimeError as e:
        return {
            "seed": seed,
            "total": 0,
            "items": [],
            "engine": "rule",
            "notice": str(e),
        }

    if not keywords:
        return {
            "seed": seed,
            "total": 0,
            "items": [],
            "engine": "rule",
            "notice": "没有抓取到相关热词，可能关键词太窄或接口被限。",
        }

    if not llm.is_configured():
        return {
            "seed": seed,
            "total": len(keywords),
            "items": _rule_items(seed, keywords[:top_n]),
            "engine": "rule",
            "notice": "未配置 AI Key，仅展示原始热词。",
        }

    try:
        raw = llm.chat_json(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_prompt(seed, keywords[:top_n])},
            ],
            temperature=0.4,
            max_tokens=2500,
        )
        if not isinstance(raw, dict) or "items" not in raw:
            raise llm.LLMUnavailable("模型返回结构不正确")

        out = []
        for it in raw["items"]:
            if not isinstance(it, dict):
                continue
            try:
                score = float(it.get("purchase_intent", 0))
            except (TypeError, ValueError):
                score = 0.0
            out.append({
                "keyword": it.get("keyword", ""),
                "purchase_intent": round(max(0.0, min(1.0, score)), 2),
                "category": it.get("category", "—"),
                "content_angle": it.get("content_angle", "—"),
                "trend": it.get("trend", "—"),
                "source": "llm",
            })

        # 对齐：模型可能丢掉或改名某些词，按原始顺序补
        seen = {x["keyword"]: x for x in out}
        final = []
        for k in keywords[:top_n]:
            if k in seen:
                final.append(seen[k])
            else:
                # 用模板补
                item = _rule_item(seed, k)
                item["source"] = "rule"
                final.append(item)
        final.sort(key=lambda x: -x["purchase_intent"])

        return {
            "seed": seed,
            "total": len(final),
            "items": final,
            "engine": "llm",
            "notice": None,
        }

    except llm.LLMUnavailable as e:
        return {
            "seed": seed,
            "total": len(keywords[:top_n]),
            "items": _rule_items(seed, keywords[:top_n]),
            "engine": "rule",
            "notice": f"AI 解读暂不可用：{e}",
        }


def _rule_items(seed: str, keywords: list[str]) -> list[dict]:
    items = [_rule_item(seed, k) for k in keywords]
    items.sort(key=lambda x: -x["purchase_intent"])
    return items


def _rule_item(seed: str, keyword: str) -> dict:
    """没有 LLM 时的极简规则：按关键词特征给基础分和内容建议。"""
    text = keyword
    score = 0.45
    angle = f"围绕「{keyword}」做搜索流量内容"
    trend = "搜索热度较高"

    if any(w in text for w in ["推荐", "哪个好", "怎么选", "选购"]):
        score = 0.85
        angle = "做选购指南/横评内容"
        trend = "强购买决策词"
    elif any(w in text for w in ["家用", "车用", "猫毛", "宠物", "除螨", "小户型"]):
        score = 0.75
        angle = "做场景痛点解决方案"
        trend = "场景化需求明确"
    elif any(w in text for w in ["对比", "区别", "VS", "和"]):
        score = 0.8
        angle = "做两款产品对比测评"
        trend = "对比决策需求"
    elif any(w in text for w in ["价格", "多少钱", "便宜", "优惠", "券"]):
        score = 0.7
        angle = "做价格带解读/优惠信息"
        trend = "价格敏感型流量"
    elif any(w in text for w in ["配件", "滤芯", "刷头", "电池"]):
        score = 0.55
        angle = "做耗材/配件复购内容"
        trend = "存量用户复购需求"
    elif any(w in text for w in ["正品", "假货", "高仿", "代购"]):
        score = 0.3
        angle = "谨慎处理，避免合规风险"
        trend = "注意合规"

    return {
        "keyword": keyword,
        "purchase_intent": round(score, 2),
        "category": seed,
        "content_angle": angle,
        "trend": trend,
        "source": "rule",
    }
