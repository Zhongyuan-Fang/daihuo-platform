"""① 搜索电商意向识别 —— LLM 增强版。

做什么：
给一批搜索词，判断哪些是"真想买东西的人搜的"，哪些是纯资讯、纯闲聊。
输出每个词的意向分、品类、内容切入角度。

为什么必须用 LLM：
关键词匹配只能认"吸尘器""多少钱"这种字面信号。
但用户搜「家里猫毛满天飞怎么办」——一个字面信号都没有，却是极强的购买前夜。
只有语义理解能判断这种词。

但为什么还要保留本地算法：
1. LLM 会超时、会欠费、会抽风。降级时必须还能出结果。
2. 混合策略：先用规则算一个"字面分"，再让 LLM 做语义判断，
   两者结合比任何单一方都稳。
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import engine, llm

# 一次最多送多少个词给 LLM。太多会让模型漏项、输出被截断。
BATCH_SIZE = 40

SYSTEM_PROMPT = """你是一个电商内容团队的搜索意图分析师。

你的任务：判断一批搜索词里，哪些背后是"有购买意向的人"。

判断标准（按重要性排序）：
1. 有明确商品/品类指向 —— 想买某个东西
2. 有决策意图 —— 在比较、在犹豫、在找推荐（哪个好、值不值、怎么选）
3. 有场景痛点 —— 描述生活里的麻烦，正在找解决方案（这类最容易被忽略，但购买意向往往最强）
4. 有价格意图 —— 关心多少钱、有没有优惠

不算购买意向的：
- 纯知识科普（什么是量子力学）
- 纯娱乐八卦（某某明星新剧）
- 纯工具查询（天气预报、翻译）
- 已经完全解决的历史问题

输出要求：
- 严格输出 JSON，不要任何解释文字，不要 markdown 围栏
- 格式：{"results": [{"query": "原词", "score": 0.0-1.0, "category": "品类", "reason": "一句话理由", "angle": "内容切入角度"}]}
- score 含义：0.9+ 强购买意向 / 0.7-0.9 明确意向 / 0.5-0.7 可能有意向 / 0.3-0.5 弱 / 0.3 以下不是购买词
- category 用简短品类名，如：家用电器、宠物用品、美妆个护、食品饮料、服饰鞋包、数码3C、母婴用品、家居日用、其他
- angle 是建议怎么写内容，如：多品牌横评、避坑指南、场景解决方案、价格带对比
- results 必须包含输入的每一个词，顺序保持一致，不许漏、不许加
"""


def _chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def _llm_batch(queries: list[str]) -> dict[str, dict[str, Any]]:
    """把一批词交给 LLM，返回 {query: 判断结果}。

    任何异常都往外抛，由上层决定降级。
    """
    user_msg = (
        "请判断下面这些搜索词：\n\n"
        + "\n".join(f"{i + 1}. {q}" for i, q in enumerate(queries))
    )

    data = llm.chat_json(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,
        max_tokens=300 + len(queries) * 90,
    )

    rows = data.get("results") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise llm.LLMUnavailable("模型返回结构不对")

    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        q = str(r.get("query", "")).strip()
        if not q:
            continue
        try:
            score = float(r.get("score", 0))
        except (TypeError, ValueError):
            score = 0.0
        out[q] = {
            "score": max(0.0, min(1.0, score)),
            "category": str(r.get("category") or "未分类").strip(),
            "reason": str(r.get("reason") or "").strip(),
            "angle": str(r.get("angle") or "清单推荐").strip(),
        }
    return out


def _rule_result(q: str) -> dict[str, Any]:
    """退回本地算法，拿单条结果。"""
    try:
        rows = engine.analyze_queries(q)
        if rows:
            r = rows[0]
            return {
                "score": float(r.get("score", 0)),
                "category": r.get("category", "未分类"),
                "reason": "（规则判断）命中：" + (r.get("buy_signals") or "弱信号"),
                "angle": r.get("angle", "清单推荐"),
                "buy_signals": r.get("buy_signals", ""),
            }
    except Exception:
        pass
    return {
        "score": 0.0,
        "category": "未分类",
        "reason": "（规则判断）无法识别",
        "angle": "清单推荐",
        "buy_signals": "",
    }


def analyze(raw_text: str) -> dict[str, Any]:
    """主入口。

    返回：
        results      按意向降序的完整列表
        high_value   score >= 0.7 的强意向词
        total        总词数
        engine       'llm' 或 'rule'，让前端知道这次用的是什么
        summary      人话总结
        notice       降级原因（如果有）
    """
    queries = []
    seen = set()
    for line in re.split(r"[\n;；,，]", raw_text or ""):
        q = line.strip()
        if q and q not in seen:
            seen.add(q)
            queries.append(q)

    if not queries:
        return {
            "results": [], "high_value": [], "total": 0,
            "engine": "none", "summary": "没有输入搜索词", "notice": "",
        }

    notice = ""
    merged: dict[str, dict[str, Any]] = {}
    used_llm = False

    if llm.is_configured():
        try:
            for batch in _chunks(queries, BATCH_SIZE):
                merged.update(_llm_batch(batch))
            used_llm = True
        except llm.LLMUnavailable as e:
            notice = f"AI 判断暂时不可用（{e}），已退回本地规则引擎，结果仅供参考。"
            merged = {}
    else:
        notice = "未配置 AI 密钥，当前使用本地规则引擎，建议配置后获得更准确的判断。"

    results: list[dict[str, Any]] = []
    llm_hits = 0
    for q in queries:
        if q in merged:
            item = dict(merged[q])
            item["source"] = "llm"
            llm_hits += 1
        else:
            item = _rule_result(q)
            item["source"] = "rule"
        item["query"] = q
        results.append(item)

    # 如果一个词 LLM 都没覆盖到，说明模型整体跑偏了，整批退回规则
    if used_llm and llm_hits == 0:
        notice = "AI 返回结果无法匹配输入词，已全部退回本地规则引擎。"
        results = []
        for q in queries:
            item = _rule_result(q)
            item["source"] = "rule"
            item["query"] = q
            results.append(item)
        used_llm = False

    results.sort(key=lambda r: r["score"], reverse=True)
    high_value = [r for r in results if r["score"] >= 0.7]

    engine_label = "llm" if used_llm else "rule"
    if used_llm:
        summary = (
            f"共 {len(results)} 个词，AI 判断出 {len(high_value)} 个强购买意向词"
            if high_value
            else f"共 {len(results)} 个词，暂时没有明显购买意向的"
        )
    else:
        summary = (
            f"共 {len(results)} 个词，规则引擎筛出 {len(high_value)} 个高意向词"
            if high_value
            else f"共 {len(results)} 个词，暂时没有高意向的"
        )

    return {
        "results": results,
        "high_value": high_value,
        "total": len(results),
        "engine": engine_label,
        "summary": summary,
        "notice": notice,
    }
