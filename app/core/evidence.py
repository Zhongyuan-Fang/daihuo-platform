"""判断依据（Evidence）—— 把"分数怎么来的"讲清楚。

为什么单独一个模块：
平台里所有打分（搜索词意向分、商品热度分、选品综合分）原来只输出一个数字，
用户看不懂，也无法验证，只能选择相信或不相信。

这里统一把"维度 → 权重 → 命中情况 → 得分"结构化输出，
前端就能画成一张可读的依据表。所有函数都是纯计算，不碰网络。
"""
from __future__ import annotations

from typing import Any


def _level(score: float) -> str:
    if score >= 0.75:
        return "高"
    if score >= 0.5:
        return "中"
    if score >= 0.25:
        return "低"
    return "无"


# ============================================================
# ① 搜索词意向分 —— 四维标准
# ============================================================

# 权重之和 = 1.0。这是对用户公开的标准，改这里前端文案会同步变。
INTENT_WEIGHTS = {
    "demand": {"label": "需求明确度", "weight": 0.25,
               "desc": "有没有说清想要什么品类/商品"},
    "purchase": {"label": "购买接近度", "weight": 0.30,
                 "desc": "是在求方案、求推荐，还是只是看知识"},
    "match": {"label": "品类匹配度", "weight": 0.25,
              "desc": "能不能落到具体可带货的品类"},
    "convert": {"label": "内容转化空间", "weight": 0.20,
                "desc": "内容里能不能自然放进商品推荐"},
}

# 痛点描述：用户在说"我被什么问题困扰"，这类词购买前夜特征最强
_PAIN_SIGNALS = [
    "毛多", "掉毛", "满天飞", "到处都是", "过敏", "有异味", "臭", "发霉", "难清理",
    "清不干净", "吸不干净", "太吵", "太重", "占地方", "不够用", "老是坏", "裂了",
    "头疼", "麻烦", "费劲", "累", "脏", "油", "黄", "痘痘", "脱发", "失眠",
]

# 动作/解决方案类词：用户没说品类，但说了"要解决什么"
_ACTION_SIGNALS = (
    "清洁", "除毛", "除螨", "去毛", "去味", "除味", "杀菌", "消毒", "收纳", "防潮",
    "洗地", "拖地", "擦窗", "烘干", "除湿", "加湿", "清理", "打扫",
)

# 关键词 → 各维度贡献。命中越多，该维度越高。
_DIM_SIGNALS = {
    "demand": [
        "吸尘器", "耳机", "手机", "电脑", "净化器", "扫地机", "洗碗机", "锅", "咖啡机",
        "面膜", "精华", "奶粉", "纸尿裤", "猫粮", "猫砂", "帐篷", "跑步鞋", "羽绒服",
        "空调", "冰箱", "洗衣机", "电视", "投影", "手表", "吹风机", "床垫",
        # 场景解决方案类词：用户没说"买什么"，但隐含了明确的品类需求
        *_ACTION_SIGNALS,
    ],
    "purchase": [
        "哪个好", "哪个牌子好", "怎么选", "推荐", "求推荐", "值得买", "该怎么做",
        "怎么办", "怎么清理", "怎么去", "如何", "避坑", "值不值", "对比", "还是",
        "选哪个", "买哪个", "测评", "实测", "怎么做", "用什么", "怎么解决", "有什么办法",
    ],
    "match": [
        "家用", "家里", "家庭", "有娃", "有猫", "有狗", "宠物", "租房", "小户型", "宿舍",
        "学生", "上班", "户外", "厨房", "卧室", "过敏", "地毯", "地板", "猫毛", "狗毛",
    ],
    "convert": [
        "多少钱", "价格", "预算", "便宜", "性价比", "优惠", "券", "元", "以内",
        "哪个牌子", "推荐", "清单", "装备", "工具", "用品", "耗材",
    ],
}


def intent_evidence(query: str, hits: list[dict] | None = None,
                    negatives: list[str] | None = None) -> list[dict[str, Any]]:
    """给出一个搜索词在四个维度上的得分与理由。

    hits 来自 engine.analyze_queries 的关键词命中结构（可选），
    传了就额外说明"命中了哪些词"，让依据更具体。
    """
    low = (query or "").lower()
    hit_cats = {h.get("cat"): h.get("words", []) for h in (hits or [])}
    negatives = negatives or []

    out: list[dict[str, Any]] = []

    # —— 需求明确度
    goods = [w for w in _DIM_SIGNALS["demand"] if w in low]
    scene_hit = [w for w in _DIM_SIGNALS["match"] if w in low]
    # 掉毛/毛多/过敏这类"问题描述"，本身就是强需求信号
    pain_hit = [w for w in _PAIN_SIGNALS if w in low]
    if goods:
        # 场景词 + 动作词的组合（"家庭清洁""宠物除毛"）也算说清了需求
        is_scene_solution = any(w in _ACTION_SIGNALS for w in goods)
        if is_scene_solution and scene_hit:
            s = 0.85
            why = f"描述了具体场景需求「{scene_hit[0]}+{goods[0]}」，隐含明确品类"
        else:
            s = 1.0
            why = f"直接提到品类「{goods[0]}」"
    elif hit_cats.get("品牌词"):
        s = 0.7
        why = f"提到品牌「{hit_cats['品牌词'][0]}」，隐含品类"
    elif pain_hit and scene_hit:
        s = 0.78
        why = f"描述了具体痛点「{pain_hit[0]}」，需求很明确，只差没说买什么"
    elif scene_hit:
        s = 0.55
        why = f"限定了场景「{scene_hit[0]}」，但没说清要买什么"
    else:
        s = 0.25
        why = "没提到具体品类或品牌"
    out.append({"key": "demand", **_INTENT_META("demand"), "score": round(s, 2),
                "level": _level(s), "reason": why})

    # —— 购买接近度
    buy = [w for w in _DIM_SIGNALS["purchase"] if w in low]
    if buy:
        s = min(1.0, 0.65 + 0.15 * len(buy))
        why = "出现决策型表达：" + "、".join(buy[:3])
    elif hit_cats.get("场景词"):
        s = 0.65
        why = "在描述场景痛点，通常是在找解决方案"
    elif goods:
        s = 0.45
        why = "只提到品类，还在了解阶段"
    else:
        s = 0.15
        why = "看不出购买动机"
    out.append({"key": "purchase", **_INTENT_META("purchase"), "score": round(s, 2),
                "level": _level(s), "reason": why})

    # —— 品类匹配度
    scene = scene_hit
    brands = hit_cats.get("品牌词") or []
    if goods:
        s = 0.9 if scene else 0.75
        why = (f"可落到「{goods[0]}」，且限定了场景「{scene[0]}」" if scene
               else f"可落到「{goods[0]}」")
    elif brands:
        # 只说品牌（"戴森V15和追觅V16对比"）也算落到品类，只是要靠品牌反推
        s = 0.7
        why = f"通过品牌「{brands[0]}」可反推到具体品类"
    elif scene:
        s = 0.5
        why = f"只有场景「{scene[0]}」，品类要靠推断"
    else:
        s = 0.2
        why = "落不到具体品类"
    out.append({"key": "match", **_INTENT_META("match"), "score": round(s, 2),
                "level": _level(s), "reason": why})

    # —— 内容转化空间
    conv = [w for w in _DIM_SIGNALS["convert"] if w in low]
    if buy and goods:
        s = 0.9
        why = "既有明确需求又有决策意图，推荐位能自然嵌入"
    elif pain_hit and buy:
        s = 0.85
        why = "痛点描述 + 求方案，最适合先解决问题、再给工具的结构"
    elif brands:
        s = 0.8
        why = f"在对比具体型号（{brands[0]} 等），横评可直接带链接"
    elif goods:
        s = 0.65
        why = "有明确需求落点，可以顺着给工具/用品清单"
    elif conv and scene_hit:
        s = 0.45
        why = "有价格/清单类信号，可做比价或清单"
    else:
        s = 0.1
        why = "没有可推荐的落点"
    out.append({"key": "convert", **_INTENT_META("convert"), "score": round(s, 2),
                "level": _level(s), "reason": why})

    # —— 负向信号，直接写进说明
    if negatives:
        for item in out:
            item["penalty"] = f"扣分项：{('、'.join(negatives))}"
    return out


def _INTENT_META(key: str) -> dict[str, Any]:
    m = INTENT_WEIGHTS[key]
    return {"label": m["label"], "weight": m["weight"], "desc": m["desc"]}


def intent_score_from_evidence(evidence: list[dict[str, Any]]) -> float:
    """按公开权重把四维得分合成 0~1 的意向分。"""
    total = 0.0
    for e in evidence:
        total += float(e.get("score", 0)) * float(e.get("weight", 0))
    return round(min(0.99, max(0.0, total)), 3)


def intent_conclusion(score: float) -> dict[str, str]:
    if score >= 0.8:
        return {"verdict": "强意向", "advice": "优先创作，这类词转化概率最高"}
    if score >= 0.6:
        return {"verdict": "中意向", "advice": "可以做，但要靠种草把需求讲透"}
    if score >= 0.4:
        return {"verdict": "弱意向", "advice": "适合做涨粉/科普内容，别指望直接带货"}
    return {"verdict": "无意向", "advice": "不建议作为带货选题"}


# ============================================================
# ② 商品热度分 —— 五维标准
# ============================================================

HOT_WEIGHTS = {
    "sales": {"label": "月销量", "weight": 0.35, "desc": "已成交规模，代表真实需求"},
    "commission": {"label": "佣金率", "weight": 0.30, "desc": "你的直接收入空间"},
    "price": {"label": "价格带", "weight": 0.20, "desc": "客单价是否容易冲动下单"},
    "safety": {"label": "合规安全", "weight": 0.15, "desc": "有没有极限词/功效宣称风险"},
}


def hot_evidence(row: dict[str, Any], batch_max_sales: float) -> list[dict[str, Any]]:
    """给一个商品算四维依据。所有子分都归一化到 0~1。"""
    sales = float(row.get("sales") or 0)
    rate = float(row.get("rate") or 0)
    price = float(row.get("price") or 0)
    risk = row.get("risk") or ""

    # 销量：相对批内最高值，开平方避免头部一家独大
    base = max(batch_max_sales, 1)
    s_sales = min(1.0, (sales / base) ** 0.5) if sales else 0.0
    sales_why = (f"月销 {int(sales):,}，为本批最高" if sales >= base and sales
                 else f"月销 {int(sales):,}，约为本批最高的 {sales / base * 100:.0f}%")

    # 佣金：35% 及以上记满分
    s_comm = min(1.0, rate / 0.35)
    comm_why = f"佣金率 {rate * 100:.0f}%" + ("（偏高）" if rate >= 0.25 else "（中等）" if rate >= 0.12 else "（偏低）")

    # 价格带：100~1500 最好卖，过万难冲动下单
    if price <= 0:
        s_price, price_why = 0.3, "未提供价格"
    elif price < 100:
        s_price, price_why = 0.7, f"¥{price:.0f}，低客单，决策成本低"
    elif price <= 1500:
        s_price, price_why = 1.0, f"¥{price:.0f}，主流可冲动下单区间"
    elif price <= 4000:
        s_price, price_why = 0.7, f"¥{price:.0f}，中高客单，需要更长的说服"
    else:
        s_price, price_why = 0.4, f"¥{price:.0f}，高客单，转化周期长"

    # 合规
    s_safe = 0.0 if risk else 1.0
    safe_why = risk if risk else "未检出极限词/医疗功效宣称"

    items = [
        {"key": "sales", "score": round(s_sales, 2), "reason": sales_why},
        {"key": "commission", "score": round(s_comm, 2), "reason": comm_why},
        {"key": "price", "score": round(s_price, 2), "reason": price_why},
        {"key": "safety", "score": round(s_safe, 2), "reason": safe_why},
    ]
    for it in items:
        meta = HOT_WEIGHTS[it["key"]]
        it.update({"label": meta["label"], "weight": meta["weight"], "desc": meta["desc"]})
        it["level"] = _level(it["score"])
    return items


def hot_verdict(row: dict[str, Any]) -> str:
    """给一句"带/不带"的结论。"""
    if row.get("risk"):
        return f"先处理合规问题再考虑（{row['risk']}）"
    rate = float(row.get("rate") or 0)
    sales = float(row.get("sales") or 0)
    if rate >= 0.18 and sales >= 1000:
        return "强烈建议带：卖得动且佣金高"
    if rate >= 0.12:
        return "可以带：佣金及格，靠内容拉转化"
    if sales >= 5000:
        return "适合走量：佣金低但需求大，冲粉丝增长"
    return "优先级靠后：需求和收益都不突出"


# ============================================================
# ③ 选品综合分 —— 四维标准
# ============================================================

SELECT_WEIGHTS = {
    "demand": {"label": "需求匹配", "weight": 0.40, "desc": "商品是否命中用户搜的词"},
    "comm": {"label": "佣金效率", "weight": 0.25, "desc": "佣金率相对 35% 的完成度"},
    "heat": {"label": "热度", "weight": 0.20, "desc": "销量与佣金的综合热度"},
    "price_fit": {"label": "价格匹配", "weight": 0.15, "desc": "是否落在目标价格区间"},
}


def select_evidence(row: dict[str, Any], budget: str = "", min_rate: float = 15) -> list[dict[str, Any]]:
    items = []
    for key, meta in SELECT_WEIGHTS.items():
        s = float(row.get(key) or 0)
        if key == "heat":
            # 热度在 engine 里是 0~100 的批内分，这里归一化到 0~1
            if s > 1:
                s = s / 100.0
            why = f"热度分 {int(s * 100)}/100（批内比较）"
        elif key == "demand":
            why = (f"命中用户搜索需求（匹配度 {s * 100:.0f}%）" if s >= 0.6
                   else f"只弱相关（匹配度 {s * 100:.0f}%）")
        elif key == "comm":
            why = f"佣金率 {float(row.get('rate') or 0) * 100:.0f}%，门槛 {min_rate:.0f}%"
        else:
            why = (f"价格 ¥{float(row.get('price') or 0):.0f} 在 {budget} 区间内"
                   if s > 0.5 else
                   f"价格 ¥{float(row.get('price') or 0):.0f} 不在 {budget} 区间内")
        s = min(1.0, max(0.0, s))
        items.append({
            "key": key, "label": meta["label"], "weight": meta["weight"],
            "desc": meta["desc"], "score": round(s, 2), "level": _level(s),
            "reason": why,
        })
    return items


# ============================================================
# ④ 整条链路：从选题到成稿的思考路径
# ============================================================

def pipeline_steps() -> list[dict[str, str]]:
    """给前端渲染"这条方案是怎么一步步推出来的"。"""
    return [
        {"step": "1", "title": "判断选题值不值得写",
         "gain": "避免花 3 小时写一篇没人搜的稿子"},
        {"step": "2", "title": "挑出这个选题下最能卖的商品",
         "gain": "不用自己一个个比价、算佣金"},
        {"step": "3", "title": "定下最终带货组合",
         "gain": "知道主推哪个、哪个负责引流"},
        {"step": "4", "title": "生成可直接发布的稿件",
         "gain": "省掉从空白文档开始写的半天"},
    ]
