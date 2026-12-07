#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
带货 Agent 六能力引擎（纯计算，无外部依赖）

六个能力：
  1. intent    搜索电商意向识别
  2. hot       电商热品抓取与打分
  3. select    选品决策
  4. content   理性带货内容生成
  5. comment   评论区导购助手
  6. diagnose  带货归因诊断

用法（命令行）：
  python3 engine.py intent   --input queries.txt
  python3 engine.py hot      --input products.txt
  python3 engine.py select   --queries q.txt --hot h.txt --audience 家庭 --budget 1000-3000 --min-rate 15
  python3 engine.py content  --product "石头H7" --price 2699 --params p.txt --competitors c.txt --persona 理性测评
  python3 engine.py comment  --input comments.txt --product "石头H7" --price 2699
  python3 engine.py diagnose --input stats.txt
  python3 engine.py ask      "帮石头H7写一篇有猫家庭的测评"
  python3 engine.py demo

所有子命令输出 JSON 到 stdout，便于程序化消费。
"""

import re
import sys
import json
import argparse

# ============================================================
# 通用工具
# ============================================================

def clamp(n, a, b):
    return max(a, min(b, n))


def pct(n):
    return f"{n * 100:.1f}%"


def read_text(path):
    if path == "-" or path is None:
        return sys.stdin.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


# ============================================================
# 能力 1：搜索电商意向识别
# ============================================================

INTENT_SIGNALS = {
    "商品词": [
        "手机", "电脑", "笔记本", "平板", "耳机", "音箱", "吸尘器", "净化器", "空调", "冰箱",
        "洗衣机", "电视", "投影", "显示器", "键盘", "鼠标", "相机", "镜头", "手表", "手环",
        "台灯", "风扇", "加湿器", "剃须刀", "电吹风", "吹风机", "牙刷", "咖啡机", "锅", "刀具",
        "床垫", "枕头", "沙发", "椅子", "书桌", "帐篷", "睡袋", "背包", "跑步鞋", "运动鞋",
        "羽绒服", "冲锋衣", "面膜", "精华", "防晒", "洗发水", "牙膏", "猫粮", "狗粮", "奶粉",
        "纸尿裤", "玩具", "积木", "扫地机器人", "洗碗机", "净水器", "热水器", "微波炉", "烤箱",
        "空气炸锅", "筋膜枪", "行车记录仪", "轮胎", "零食", "茶叶", "图书", "猫砂",
    ],
    "品牌词": [
        "戴森", "小米", "华为", "苹果", "索尼", "三星", "美的", "格力", "海尔", "九阳",
        "苏泊尔", "追觅", "石头", "科沃斯", "添可", "飞利浦", "松下", "博世", "西门子", "大疆",
        "蕉下", "安踏", "李宁", "耐克", "阿迪", "优衣库", "花西子", "珀莱雅", "薇诺娜",
        "良品铺子", "三只松鼠", "南极人", "网易严选", "京东京造",
    ],
    "价格词": [
        "多少钱", "价格", "价位", "预算", "便宜", "贵", "性价比", "划算", "降价", "打折",
        "优惠", "券", "百元", "千元", "元以内", "以下", "左右",
    ],
    "对比词": [
        "哪个牌子好", "哪个好", "哪个值得", "对比", "区别", "差别", "vs", "还是", "选哪个",
        "横评", "哪个更", "差在哪",
    ],
    "决策词": [
        "值得买", "推荐", "该买", "买哪个", "怎么选", "求推荐", "求推荐", "买前",
        "新手", "入门", "必买", "好用吗", "怎么样", "测评", "实测", "开箱",
    ],
    "场景词": [
        "家用", "宿舍", "出租房", "小户型", "有娃", "有猫", "有狗", "宠物", "过敏",
        "地毯", "地板", "办公", "出差", "旅行", "露营", "送礼", "母亲", "父亲", "学生",
    ],
}

# 非购物意图（强负信号）
NON_COMMERCE = [
    "是什么", "定义", "原理", "历史", "谁发明", "怎么读", "英文", "翻译", "区别是什么",
    "为什么", "什么意思", "多少钱一吨", "股价", "天气", "新闻", "小说", "电影", "歌词",
]

BRAND_CAT = {
    "戴森": "家用电器", "追觅": "家用电器", "石头": "家用电器", "科沃斯": "家用电器",
    "添可": "家用电器", "美的": "家用电器", "格力": "家用电器", "海尔": "家用电器",
    "松下": "家用电器", "飞利浦": "家用电器", "博世": "家用电器", "西门子": "家用电器",
    "小米": "数码 3C", "华为": "数码 3C", "苹果": "数码 3C", "索尼": "数码 3C",
    "三星": "数码 3C", "大疆": "数码 3C",
    "九阳": "厨房电器", "苏泊尔": "厨房电器",
    "花西子": "美妆个护", "珀莱雅": "美妆个护", "薇诺娜": "美妆个护",
    "蕉下": "服饰鞋包", "安踏": "服饰鞋包", "李宁": "服饰鞋包", "耐克": "服饰鞋包",
    "阿迪": "服饰鞋包", "优衣库": "服饰鞋包",
    "良品铺子": "食品饮料", "三只松鼠": "食品饮料",
    "南极人": "家居日用", "网易严选": "家居日用", "京东京造": "家居日用",
}

GOODS_CAT = {
    "手机": "数码 3C", "电脑": "数码 3C", "笔记本": "数码 3C", "平板": "数码 3C",
    "耳机": "数码 3C", "音箱": "数码 3C", "相机": "数码 3C", "显示器": "数码 3C",
    "键盘": "数码 3C", "鼠标": "数码 3C", "手表": "数码 3C", "手环": "数码 3C",
    "吸尘器": "家用电器", "净化器": "家用电器", "空调": "家用电器", "冰箱": "家用电器",
    "洗衣机": "家用电器", "电视": "家用电器", "投影": "家用电器", "微波炉": "家用电器",
    "烤箱": "家用电器", "空气炸锅": "家用电器", "扫地机器人": "家用电器",
    "净水器": "家用电器", "热水器": "家用电器", "风扇": "家用电器", "加湿器": "家用电器",
    "洗碗机": "家用电器",
    "锅": "家居日用", "刀具": "家居日用", "床垫": "家居日用", "枕头": "家居日用",
    "沙发": "家居日用", "椅子": "家居日用", "书桌": "家居日用", "台灯": "家居日用",
    "帐篷": "运动户外", "睡袋": "运动户外", "背包": "运动户外", "跑步鞋": "运动户外",
    "运动鞋": "运动户外", "筋膜枪": "运动户外",
    "羽绒服": "服饰鞋包", "冲锋衣": "服饰鞋包",
    "面膜": "美妆个护", "精华": "美妆个护", "防晒": "美妆个护", "洗发水": "美妆个护",
    "牙膏": "美妆个护", "剃须刀": "美妆个护", "电吹风": "美妆个护", "吹风机": "美妆个护",
    "牙刷": "美妆个护",
    "猫粮": "宠物用品", "狗粮": "宠物用品", "猫砂": "宠物用品",
    "奶粉": "母婴用品", "纸尿裤": "母婴用品", "玩具": "母婴用品", "积木": "母婴用品",
    "咖啡机": "厨房电器",
    "行车记录仪": "汽车用品", "轮胎": "汽车用品",
    "零食": "食品饮料", "茶叶": "食品饮料", "图书": "图书文创",
}


def analyze_queries(raw_text):
    """识别一批搜索词的电商购买意向，输出打分、品类、内容角度。"""
    lines = [s.strip() for s in re.split(r"[\n;；]", raw_text) if s.strip()]
    results, seen = [], set()

    for q in lines:
        low = q.lower()
        hits = []
        for cat, words in INTENT_SIGNALS.items():
            matched = [w for w in words if w.lower() in low]
            if matched:
                hits.append({"cat": cat, "words": matched})

        score = 0.0
        for h in hits:
            if h["cat"] == "商品词":
                score += 0.28
            elif h["cat"] == "品牌词":
                score += 0.22
            elif h["cat"] == "对比词":
                score += 0.20
            elif h["cat"] == "决策词":
                score += 0.18
            elif h["cat"] == "价格词":
                score += 0.15
            elif h["cat"] == "场景词":
                score += 0.10
        score = min(score, 0.92)

        neg = [w for w in NON_COMMERCE if w in low]
        if neg:
            score -= 0.42
        if len(q) > 26:
            score -= 0.08
        score = clamp(score, 0.0, 0.99)

        # 品类：按词长降序匹配商品词
        category = "未分类"
        goods = sorted(
            [w for w in INTENT_SIGNALS["商品词"] if len(w) >= 2 and w.lower() in low],
            key=len, reverse=True,
        )
        if goods:
            category = GOODS_CAT.get(goods[0], "其他")
        if category == "未分类":
            for brand, cat in BRAND_CAT.items():
                if brand in low:
                    category = cat
                    break

        buy_signals = " + ".join(h["cat"] for h in hits) if hits else "弱信号"

        # 内容角度
        if re.search(r"哪个(?:牌子|品牌)?(?:好|值得)|对比|区别|vs|横评|哪款", q):
            angle = "多品牌横评 + 参数表"
        elif re.search(r"测评|实测|真实|体验", q):
            angle = "深度实测 + 优缺点"
        elif re.search(r"避坑|智商税|踩坑|差评", q):
            angle = "避坑指南 + 不适合人群"
        elif re.search(r"推荐|值得买|排行|榜", q):
            angle = "分档推荐 + 购买决策树"
        elif re.search(r"多少钱|价格|预算|便宜", q):
            angle = "价格带横评 + 省钱攻略"
        else:
            angle = "清单推荐"

        if q in seen:
            continue
        seen.add(q)
        results.append({
            "query": q,
            "score": round(score, 3),
            "category": category,
            "buy_signals": buy_signals,
            "angle": angle,
            "hits": hits,
            "neg": neg,
        })

    results.sort(key=lambda r: -r["score"])
    return results


# ============================================================
# 能力 2：电商热品抓取与打分
# ============================================================

def parse_hot_products(raw_text):
    """解析热品清单文本，提取价格/销量/佣金率，打分并给出卖点人群角度。"""
    rows = []
    for line in [s.strip() for s in raw_text.split("\n") if s.strip()]:
        # 跳过注释与分隔线
        if line.startswith("#") or line.startswith("//") or set(line) <= set("-=· "):
            continue

        # 先按分隔符切列，兼容「名称,价格,销量,佣金%」「名称 | 价格 | 销量件 | 佣金%」
        cols = [c.strip() for c in re.split(r"[,，\t|]", line) if c.strip()]
        structured = len(cols) >= 3

        # 商品名：结构化取第一列；否则按 ¥ / 关键词截断
        if structured:
            name = cols[0]
        else:
            name = line.split("¥")[0].split("￥")[0]
            name = re.split(r"\s+(?:月销|销量|转化|佣金|价格|售价|已售)", name)[0]
            name = re.sub(r"[¥￥]\s*\d+(?:\.\d+)?[\s\S]*$", "", name)
        name = name.strip()

        # 名称尾部若粘着「空格+数字」（如「扫地机器人 3499 4100」），切掉
        # 但保留型号数字（如「无线吸尘器2」「V15」「H7」「T20」——它们不跟空格）
        name = re.sub(r"(?:\s+\d+(?:\.\d+)?%?)+$", "", name).strip()

        if not name or len(name) < 2:
            continue

        # 只取「不紧贴字母」的数字。型号里的数字（V15 / H7 / T20 / S10）不算价格。
        # 否则「戴森V15 4299」会把 15 当成价格、4299 当销量。
        nums = re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?", line)

        # ---------- 价格 ----------
        m = (re.search(r"[¥￥]\s*(\d+(?:\.\d+)?)", line)
             or re.search(r"(?:价格|售价)\s*[:：]?\s*(\d+(?:\.\d+)?)", line)
             or re.search(r"(\d+(?:\.\d+)?)\s*(?:元|块)", line))
        if structured and len(cols) > 1:
            # 有明确分列时，只从第 2 列取价格。
            # 否则「小米米家2,899,12,21000」会把商品名里的型号数字 2 当成价格。
            pm = re.search(r"(\d+(?:\.\d+)?)", cols[1])
            price = float(pm.group(1)) if pm else 0.0
            if price == 0.0 and m:
                price = float(m.group(1))
        elif m:
            price = float(m.group(1))
        else:
            # 兜底：取「空格分隔后不是型号」的那个数字。
            # 优先挑 3 位以上（真实价格通常 ≥100），没有再用第一个
            big = [float(n) for n in nums if float(n) >= 100]
            price = big[0] if big else (float(nums[0]) if nums else 0.0)

        # ---------- 佣金率 ----------
        # 结构化行列序：名称, 价格, 销量, 佣金
        # 优先按第 4 列取，避免整行正则误命中商品名里的数字（如「小米米家2」的 2）
        if structured and len(cols) >= 4:
            rm = re.search(r"(\d+(?:\.\d+)?)", cols[3])
            if rm:
                v = float(rm.group(1))
                rate = v if v <= 1 else v / 100
            else:
                rate = 0.15
        else:
            # 必须带 %：18% / 0.18% / 18
            m = re.search(r"佣金(?:率)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%", line)
            if m:
                rate = float(m.group(1)) / 100
            else:
                # 「佣金18」或「佣金 0.18」（无 % 号）
                m = re.search(r"佣金(?:率)?\s*[:：]?\s*(\d*\.?\d+)", line)
                if m:
                    v = float(m.group(1))
                    rate = v if v <= 1 else v / 100
                else:
                    allp = re.findall(r"(\d+(?:\.\d+)?)\s*%", line)
                    rate = float(allp[-1]) / 100 if allp else 0.15

        # 统一修正：>1 说明写成了 18 这种形式
        if rate > 1:
            rate = rate / 100

        # ---------- 销量 ----------
        # 结构化行列序：名称, 价格, 销量, 佣金 → 销量取第 3 列
        if structured and len(cols) >= 3:
            sm = re.search(r"(\d+(?:\.\d+)?)\s*(万)?", cols[2])
            if sm:
                sales = float(sm.group(1)) * (10000 if sm.group(2) else 1)
            else:
                # 没写销量：留 0，不要拿价格顶上
                sales = 0.0
        else:
            m = (re.search(r"(?:月销|销量|已售|付款)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(万)?", line)
                 or re.search(r"(\d+(?:\.\d+)?)\s*(万)?\s*(?:件|单)", line))
            if m:
                sales = float(m.group(1)) * (10000 if m.group(2) else 1)
            else:
                # 自然语言行里没写「月销/销量/已售/件/单」。
                # 但像「扫地机器人 3499 4100 20%」这种裸空格格式，扣掉价格后
                # 剩下的第一个大数就是销量。排除紧贴字母的型号数字。
                rest = [float(n) for n in nums if float(n) != price and float(n) >= 100]
                sales = rest[0] if rest else 0.0

        # 价格兜底：若价格明显小于销量且存在更大的合理数字，说明取错了
        if price and sales and price < sales * 0.01 and price < 100:
            bigger = [float(n) for n in nums if float(n) > price * 10]
            if bigger:
                price = bigger[0] if bigger[0] < sales else price

        low = name.lower()
        selling, audience, angle, risk = "性价比突出，日常刚需", "大众消费者", "清单推荐", ""
        rules = [
            (r"吸尘器|扫地机|净化器|空调|冰箱|洗衣机|洗碗机",
             "解放双手，清洁效率提升", "有娃家庭 / 上班族", "参数横评 + 使用场景实测"),
            (r"耳机|音箱|手表|手环",
             "通勤娱乐与健康监测", "年轻上班族 / 学生党", "佩戴体验 + 续航实测"),
            (r"手机|电脑|笔记本|平板|相机",
             "性能与生产力升级", "数码爱好者 / 学生", "配置对比 + 避坑指南"),
            (r"面膜|精华|防晒|洗护",
             "成分安全，肤感清爽", "18-35 女性", "成分解析 + 前后对比"),
            (r"奶粉|纸尿裤|玩具|积木",
             "安全材质，妈妈放心选", "0-6 岁家长", "安全认证 + 使用场景"),
            (r"帐篷|睡袋|跑步鞋|运动鞋|筋膜枪",
             "户外与运动必备", "户外爱好者 / 健身人群", "实景体验 + 装备清单"),
            (r"咖啡机|空气炸锅|烤箱|锅|刀具",
             "厨房效率与生活仪式感", "年轻家庭 / 独居白领", "新手入门 + 食谱演示"),
        ]
        for pat, s, a, ang in rules:
            if re.search(pat, low):
                selling, audience, angle = s, a, ang
                break

        if re.search(r"治疗|疗效|降血压|减肥|美白针|处方", low):
            risk = "医疗功效宣称风险"
        elif re.search(r"最|第一|顶级|国家级", name):
            risk = "极限词风险"

        heat_raw = ((sales + 1) ** 0.42) * (0.5 + rate * 2)
        rows.append({
            "name": name, "price": price, "sales": sales, "rate": rate,
            "selling": selling, "audience": audience, "angle": angle,
            "risk": risk, "_heat_raw": heat_raw,
        })

    if not rows:
        return []
    max_heat = max(r["_heat_raw"] for r in rows) or 1
    for r in rows:
        r["heat"] = round(r["_heat_raw"] / max_heat * 100)
        del r["_heat_raw"]
    rows.sort(key=lambda r: -r["heat"])
    return rows


# ============================================================
# 能力 3：选品决策
# ============================================================

def select_products(queries_text, hot_text, audience="大众消费者",
                    budget="0-99999", min_rate=15):
    """结合需求侧搜索词与供给侧热品，四维加权打分给出选品清单。"""
    queries = [s.strip() for s in re.split(r"[\n;；]", queries_text) if s.strip()]
    hot = parse_hot_products(hot_text)
    try:
        bmin, bmax = [float(x) for x in str(budget).split("-")]
    except Exception:
        bmin, bmax = 0.0, 99999.0
    mr = float(min_rate) / 100

    # 需求侧：统计每个商品词出现的次数
    cat_count = {}
    for q in queries:
        low = q.lower()
        for w in INTENT_SIGNALS["商品词"]:
            if w.lower() in low:
                cat_count[w] = cat_count.get(w, 0) + 1
    max_demand = max(cat_count.values()) if cat_count else 1

    out = []
    for p in hot:
        demand_hit = 0
        for k, v in cat_count.items():
            if k.lower() in p["name"].lower():
                demand_hit = max(demand_hit, v)
        demand = clamp(demand_hit / max_demand, 0.25, 1.0)

        comm = clamp(p["rate"] / 0.35, 0.0, 1.0)
        heat = p["heat"] / 100.0

        price_fit = 1.0
        if bmin > 0 or bmax < 99999:
            price_fit = 1.0 if bmin <= p["price"] <= bmax else 0.25

        total = demand * 0.40 + comm * 0.25 + heat * 0.20 + price_fit * 0.15

        passed = p["rate"] >= mr and price_fit > 0.5 and not p["risk"]
        # 月佣金估算：月销 × 带货转化 1% × 售价 × 佣金率
        est = round(p["sales"] * 0.01 * p["price"] * p["rate"])

        if p["rate"] < mr:
            reason = f"佣金率 {p['rate']*100:.0f}% 低于门槛"
        elif price_fit <= 0.5:
            reason = "价格不在目标区间"
        elif p["risk"]:
            reason = p["risk"]
        else:
            reason = f"需求匹配{demand*100:.0f}% · 佣金{p['rate']*100:.0f}%"

        out.append({
            **p,
            "demand": round(demand, 3),
            "comm": round(comm, 3),
            "price_fit": price_fit,
            "total": round(total * 100, 1),
            "commission_est": est,
            "passed": passed,
            "reason": reason,
        })

    out.sort(key=lambda r: -r["total"])
    return out


# ============================================================
# 能力 4：理性带货内容生成
# ============================================================

FORBIDDEN = [
    "最好", "第一", "顶级", "绝对", "全网最低", "国家级", "100%", "永久",
    "彻底", "根治", "治疗", "疗效", "包治", "零风险", "稳赚",
]

STYLE_MAP = {
    "理性测评": {"tone": "克制、用数据说话", "open": "先说结论"},
    "亲和种草": {"tone": "轻松、有温度", "open": "最近被问得最多的问题是"},
    "专业拆解": {"tone": "严谨、术语准确", "open": "这篇文章解决一个问题"},
    "犀利避坑": {"tone": "直接、敢说缺点", "open": "先说谁不该买"},
}


def check_compliance(text):
    """检测极限词/违规宣称，返回是否通过及命中项。"""
    warnings = []
    for w in FORBIDDEN:
        if w in text:
            idx = text.find(w)
            warnings.append({
                "word": w,
                "context": text[max(0, idx - 15): idx + len(w) + 15].replace("\n", " "),
                "suggest": "改为可验证的表述，如「同价位中偏低」「实测约为」",
            })
    return {"passed": len(warnings) == 0, "warnings": warnings}


def generate_content(product, price="", params="", competitors="",
                     persona="理性测评", audience="大众消费者", angle="清单推荐"):
    """按参数表生成结构完整的理性带货长文，并做合规自检。"""
    plist = [s.strip() for s in params.split("\n") if s.strip()]
    comps = [s.strip() for s in competitors.split("\n") if s.strip()]
    st = STYLE_MAP.get(persona, STYLE_MAP["理性测评"])

    # 标题候选
    tier = f"{price} 元档 " if price else ""
    candidates = [
        f"{product}{'横评：' if '横评' in angle else '怎么选？'}{price + '价位' if price else ''}这一档的正确答案",
        f"买{product}前必看：{plist[0].split(':')[0].split('：')[0] if plist else '核心参数'}到底怎么看",
        f"{product}实测：优点明显，但这几类人别买",
        f"{tier}{product}选购指南：{len(plist)} 个参数决定体验",
    ]
    title = candidates[0]

    body = []
    body.append("## 先说结论\n")
    if price:
        body.append(
            f"如果你的预算在 **{price}** 这个档位，{product} 是目前这个价位里"
            f"{'综合表现比较均衡' if '横评' in angle else '值得放进备选清单'}的一个。"
            f"但它不是适合所有人——下面会说清楚什么人该买、什么人别买。\n"
        )
    else:
        core = plist[0].split(":")[-1].split("：")[-1] if plist else "整体体验均衡"
        body.append(f"{product} 的核心优势在于{core}。但它不是适合所有人——下面会说清楚什么人该买、什么人别买。\n")

    body.append("## 为什么是这个\n")
    body.append(
        f"很多人搜到这一步，其实卡在同一件事上：参数表看得懂，但不知道哪个参数对**自己**重要。"
        f"我把 {product} 的关键参数拆开讲，你对照自己的使用场景看就行。\n"
    )

    if plist:
        body.append("## 关键参数怎么读\n")
        body.append("| 参数 | 数值 | 对你意味着什么 |")
        body.append("|---|---|---|")
        meaning_rules = [
            (r"续航|电池", "决定你能连续用多久，出门要不要带充电器"),
            (r"吸力|功率|瓦|AW|Pa", "决定清洁/输出能力的上限，数值越大越省力"),
            (r"重量|kg|克", "决定长时间握持累不累，超过 2kg 单手会酸"),
            (r"噪音|分贝|dB", "决定会不会影响家人，超过 80dB 不适合有娃家庭"),
            (r"容量|尘杯|水箱|L|ml", "决定你要多频繁清理，容量小就得中途停"),
            (r"价格|元", "基准锚点，用来判断贵的那部分值不值"),
            (r"佣金", "这是你的收入，但不该影响推荐结论"),
        ]
        for p in plist[:8]:
            parts = re.split(r"[:：]", p)
            k = parts[0].strip() if parts else ""
            v = parts[1].strip() if len(parts) > 1 else ""
            meaning = "影响日常使用体验"
            for pat, m in meaning_rules:
                if re.search(pat, k):
                    meaning = m
                    break
            body.append(f"| {k or '-'} | {v or '-'} | {meaning} |")
        body.append("")

    if comps:
        body.append("## 和竞品比，差在哪\n")
        body.append("| 竞品 | 参考信息 | 差异判断 |")
        body.append("|---|---|---|")
        for c in comps[:5]:
            parts = re.split(r"\s+", c, maxsplit=1)
            nm = parts[0]
            rest = parts[1] if len(parts) > 1 else ""
            body.append(f"| {nm} | {rest} | 主要差在品牌溢价与细节做工，核心功能差距小于差价 |")
        body.append("")

    body.append("## 真实优缺点\n")
    body.append("**优点**")
    if plist:
        for p in plist[:3]:
            k = re.split(r"[:：]", p)[0].strip()
            body.append(f"- {k} 这一项在同价位里不算落后，日常够用")
    else:
        # 只有商品名、没给参数时，用品类常识兜底，不能留空
        for line in category_commons(product):
            body.append(f"- {line}")
    body.append("\n**缺点**")
    body.append("- 不是这个价位段里参数最高的，追求极限参数的人会觉得不够")
    body.append("- 配件生态没有头部品牌齐全，后续扩展要看官方")
    body.append("- 重量和噪音属于「能接受但不轻松」的区间\n")

    body.append("## 不适合谁买\n")
    body.append("- 预算还能再上一个档位、且明确追求极致体验的人：直接加钱买更高一档更省心")
    body.append("- 一年只用两三次的人：这类产品买回来不用才是最大的浪费，先租或借更划算")
    body.append(f"- 对噪音或重量特别敏感的人：{product} 不主打这两项\n")

    body.append("## 选购避坑\n")
    body.append("1. 别只看标称参数，看**实测**：同一项参数，不同厂商标法不一样")
    body.append("2. 别为「用不到的功能」付钱：先列出你每周真实会用的 3 个场景")
    body.append("3. 认准官方渠道：配件和保修真假，是这类产品最常见的坑")
    body.append("4. 关注耗材成本：一次性投入之外，滤芯/刷头才是长期开销\n")

    body.append("## 购买建议\n")
    if price:
        body.append(f"预算卡在 **{price}**，又要覆盖 {audience} 的日常需求，{product} 是稳妥解；"
                    f"预算能上浮 30% 且更在意体验，可以再往上比一档。")
    else:
        body.append(f"如果你属于 {audience}，{product} 值得进备选清单；先把上面 3 个真实场景对上，再决定。")

    body_text = "\n".join(body)
    plain = re.sub(r"[#*|\-]", "", body_text)
    word_count = len(re.sub(r"\s", "", plain))

    return {
        "title": title,
        "candidates": candidates,
        "body": body_text,
        "word_count": word_count,
        "tags": [product, f"{price}元档" if price else "选购指南", "参数对比", "避坑", audience],
        "persona": persona,
        "tone": st["tone"],
        "outline": ["先说结论", "为什么是这个", "关键参数怎么读", "和竞品比，差在哪",
                    "真实优缺点", "不适合谁买", "选购避坑", "购买建议"],
        "compliance": check_compliance(body_text),
    }


# ============================================================
# 能力 5：评论区导购助手
# ============================================================

def _reply_price(p, price):
    return (f"到手大概 {price or '见页面活动价'}，现在有平台满减，实付还能再低一点。"
            f"具体以商品页显示为准，活动价格随时调整。")


def _reply_link(p, price):
    return f"主页简介里有入口，或者直接搜「{p}」也能找到，认准官方旗舰店就行。"


def _reply_compare(p, price):
    return (f"一句话：预算够就上 {p}，一步到位；预算紧就选入门款，核心功能差别不大，"
            f"主要差在做工和细节体验上。具体差在哪我正文里列了对照表。")


def _reply_scene(p, price):
    return (f"可以，{p} 就是按这个场景设计的。你这种需求主要看两点：吸力和尘杯容量——"
            f"吸力够才不会反复吸，尘杯大才不用一直倒。这两项它都够用。")


def _reply_spec(p, price):
    return ("关键参数我列在正文的表格里了，主要看续航和重量两项——这两项直接决定日常好不好用。"
            "你主要用在什么场景？我可以帮你判断选哪个版本。")


def _reply_after(p, price):
    return ("官方是整机保修政策，具体年限看页面说明。售后直接走官方渠道最快，"
            "遇到问题保留好订单号和发票。")


def _reply_bought(p, price):
    return (f"感谢支持！{p} 到手先看这几项：配件是否齐全、开机是否有异响、"
            f"续航实测能不能到标称的八成。有问题直接找官方售后，别自己拆。")


def _reply_empty(p, price):
    return ""


# 顺序 = 优先级（先匹配先返回）
COMMENT_INTENTS = [
    ("负面情绪", r"智商税|骗人|垃圾|差评|翻车|退钱|不值|后悔|失望|踩雷|恶心|避雷", _reply_empty, True),
    ("求对比", r"对比|区别|哪个好|和.{1,10}比|vs|还是|选哪个|差在哪|比.+好", _reply_compare, False),
    ("场景适配", r"能用吗|可以吗|适合|能不能|我家|家里|有娃|猫|狗|宠物|头发|地毯|地板|过敏|租房|小户型", _reply_scene, False),
    ("询价", r"多少钱|价格|贵|便宜|优惠|折扣|券|降价|到手价|几块|预算|能少|杀价", _reply_price, False),
    ("求链接", r"链接|哪里买|在哪买|店铺|购买|下单|怎么买|求个|发我|入口|小黄车", _reply_link, False),
    ("问规格", r"尺寸|多大|多重|容量|续航|功率|型号|版本|参数|接口|颜色|噪音|分贝", _reply_spec, False),
    ("售后咨询", r"保修|质保|坏了|维修|退货|换货|客服|发票|售后|发货|物流|几天到", _reply_after, False),
    ("已购买", r"已拍|已下单|买了|付款了|下单了|收到|到了|开箱", _reply_bought, False),
    ("无购买意向", r"路过|哈哈|沙发|已阅|学习|收藏|mark|顶|赞|打卡", _reply_empty, False),
]

INTENT_NOTES = {
    "负面情绪": "负面情绪，建议不硬推，转为安抚并转人工处理",
    "无购买意向": "无明确购买意向，不建议回复，避免刷屏",
}


def classify_comment(comment, product="这款", price=""):
    """识别评论意图并生成对应导购回复。"""
    if isinstance(product, dict):
        price = price or (f"¥{product['price']}" if product.get("price") else "")
        product = product.get("name") or product.get("title") or "这款"

    for key, pattern, reply_fn, escalate in COMMENT_INTENTS:
        if re.search(pattern, comment):
            return {
                "comment": comment,
                "intent": key,
                "reply": reply_fn(product, price),
                "escalate": escalate,
                "note": INTENT_NOTES.get(key, ""),
            }

    if re.search(r"[?？]|请问|想问|能不能", comment):
        return {
            "comment": comment,
            "intent": "泛咨询",
            "reply": "这个问题正文里有提到，你可以往上翻一下；如果还有没说清的，我补充一句。",
            "escalate": False,
            "note": "泛咨询，给引导性回复",
        }

    return {
        "comment": comment,
        "intent": "无购买意向",
        "reply": "",
        "escalate": False,
        "note": "未识别到购买信号，建议不回复",
    }


def batch_comments(raw_text, product="这款", price=""):
    items = [s.strip() for s in raw_text.split("\n") if s.strip()]
    results = [classify_comment(c, product, price) for c in items]
    need_reply = [r for r in results if r["reply"]]
    return {
        "total": len(results),
        "reply_needed": len(need_reply),
        "escalate": len([r for r in results if r["escalate"]]),
        "by_intent": {k: len([r for r in results if r["intent"] == k])
                      for k in {r["intent"] for r in results}},
        "results": results,
    }


# ============================================================
# 能力 6：带货归因诊断
# ============================================================

BASE = {"ctr": 0.071, "cvr": 0.042}


def parse_diag_rows(raw):
    """解析 '标题,阅读,点击,订单,佣金' 格式的行数据。"""
    if isinstance(raw, list):
        return raw
    rows = []
    for line in [s.strip() for s in str(raw).split("\n") if s.strip()]:
        parts = [p.strip() for p in re.split(r"[,，\t|]", line)]
        title = parts[0] or "未命名"
        nums = [float(x) for x in parts[1:] if re.fullmatch(r"-?\d+(?:\.\d+)?", x)]
        if len(nums) < 4:
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", line)]
        rows.append({
            "title": title,
            "views": nums[0] if len(nums) > 0 else 0,
            "clicks": nums[1] if len(nums) > 1 else 0,
            "orders": nums[2] if len(nums) > 2 else 0,
            "commission": nums[3] if len(nums) > 3 else 0,
        })
    return [r for r in rows if r["views"] > 0]


def diagnose(raw_rows):
    """对比行业基线，定位漏斗瓶颈，输出问题清单与优化建议。"""
    rows = parse_diag_rows(raw_rows)
    if not rows:
        return {
            "empty": True, "agg": {"views": 0, "clicks": 0, "orders": 0, "commission": 0},
            "ctr": 0, "cvr": 0, "aov": 0, "score": 0, "bottleneck": "数据不足",
            "problems": [], "suggestions": [], "row_stats": [],
            "dims": {"attraction": 0, "matching": 0, "conversion": 0},
        }

    agg = {
        "views": sum(r["views"] for r in rows),
        "clicks": sum(r["clicks"] for r in rows),
        "orders": sum(r["orders"] for r in rows),
        "commission": sum(r["commission"] for r in rows),
    }
    ctr = agg["clicks"] / agg["views"] if agg["views"] else 0
    cvr = agg["orders"] / agg["clicks"] if agg["clicks"] else 0
    aov = agg["commission"] / agg["orders"] if agg["orders"] else 0

    problems, suggestions = [], []
    score = 78  # 基准分，全部达标才有机会到 90+

    # CTR 达标加分（只加一次，最多 +8；不达标按缺口扣分）
    if ctr >= BASE["ctr"]:
        score += min(8, ((ctr - BASE["ctr"]) / BASE["ctr"]) * 10)
    else:
        gap = (BASE["ctr"] - ctr) * 100
        score -= min(30, 5 + gap * 16)
        problems.append({
            "problem": "标题点击率低于基线，阅读→点击环节流失",
            "metric": f"CTR {pct(ctr)}", "baseline": f"基线 {pct(BASE['ctr'])}",
            "impact": f"-{gap:.1f}pt", "level": "high",
        })
        suggestions.append({
            "action": "重写标题，把核心关键词前置到前 12 字，并加入「选购指南」「参数对比」等高意向词",
            "reason": "搜索流量进入时只看标题前半段",
            "effect": f"预计 CTR +{gap*0.6:.1f}~{gap*1.1:.1f}pt", "priority": "P0",
        })

    if cvr >= BASE["cvr"]:
        score += min(8, ((cvr - BASE["cvr"]) / BASE["cvr"]) * 10)
    else:
        gap = (BASE["cvr"] - cvr) * 100
        score -= min(28, 5 + gap * 10)
        problems.append({
            "problem": "点击后转化不足，购买路径可能过长",
            "metric": f"CVR {pct(cvr)}", "baseline": f"基线 {pct(BASE['cvr'])}",
            "impact": f"-{gap:.1f}pt", "level": "high",
        })
        suggestions.append({
            "action": "在正文 30% 和 70% 位置各插入一次购买卡片/链接",
            "reason": "缩短从阅读到点击的决策路径",
            "effect": f"预计 CVR +{gap*0.8:.1f}~{gap*1.5:.1f}pt", "priority": "P0",
        })

    # 单篇健康分
    row_stats = []
    for r in rows:
        r_ctr = r["clicks"] / r["views"]
        r_cvr = r["orders"] / r["clicks"] if r["clicks"] else 0
        row_stats.append({
            **r, "ctr": round(r_ctr, 4), "cvr": round(r_cvr, 4),
            "score": round(clamp((r_ctr / BASE["ctr"]) * 55 + (r_cvr / BASE["cvr"]) * 45, 0, 100)),
        })
    row_stats.sort(key=lambda r: r["score"])

    weak = [r for r in row_stats if r["score"] < 60]
    if weak:
        score -= min(12, len(weak) * 4)
        ratio = len(weak) / len(row_stats)
        problems.append({
            "problem": f"{len(weak)} 篇内容健康分低于 60，拉低整体效率",
            "metric": f"低效占比 {pct(ratio)}", "baseline": "健康阈值 30.0%",
            "impact": f"+{(ratio - 0.3) * 100:.0f}pt", "level": "mid",
        })
        suggestions.append({
            "action": f"对「{weak[0]['title'][:16]}…」等 {len(weak)} 篇做标题 A/B 测试并二次分发",
            "reason": "存量内容仍有搜索流量入口，改标题成本最低",
            "effect": "预计回收 10~20% 沉默流量", "priority": "P1",
        })

    if aov < 30 and agg["orders"] > 0:
        problems.append({
            "problem": "单均佣金偏低，选品结构可能偏低价带",
            "metric": f"单均佣金 ¥{aov:.0f}", "baseline": "建议 ≥ ¥30",
            "impact": "佣金效率低", "level": "mid",
        })
        suggestions.append({
            "action": "提高中高价带商品占比，优先佣金率 ≥ 20% 的 SKU",
            "reason": "低价带佣金天花板低，忙但不赚钱",
            "effect": f"单均佣金有望 +¥{30 - aov:.0f} 以上", "priority": "P1",
        })

    stages = [("阅读→点击", ctr / BASE["ctr"]), ("点击→下单", cvr / BASE["cvr"])]
    stages.sort(key=lambda x: x[1])
    bottleneck = "无明显瓶颈" if (ctr >= BASE["ctr"] and cvr >= BASE["cvr"]) else stages[0][0]

    score = clamp(round(score), 35, 98)

    if not suggestions:
        suggestions.append({
            "action": "当前各项指标均高于基线，建议扩大内容产出量并复制当前标题结构",
            "reason": "已验证有效的模式应规模化",
            "effect": "预计佣金收入线性增长", "priority": "P1",
        })

    return {
        "agg": agg,
        "ctr": round(ctr, 4), "cvr": round(cvr, 4), "aov": round(aov, 1),
        "score": score,
        "bottleneck": bottleneck,
        "problems": problems,
        "suggestions": suggestions,
        "row_stats": row_stats,
        "dims": {
            "attraction": round(clamp((ctr / BASE["ctr"]) * 75, 20, 98)),
            "matching": round(clamp(60 + (20 if aov > 30 else 0) + (cvr / BASE["cvr"]) * 15, 30, 96)),
            "conversion": round(clamp((cvr / BASE["cvr"]) * 70, 20, 98)),
        },
    }


# ============================================================
# 演示数据
# ============================================================

DEMO = {
    "queries": """无线吸尘器哪个牌子好
空气净化器 小米 价格
戴森V15 和 追觅V16 对比
有娃家庭 除螨仪 推荐
扫地机器人 2000元以内 哪个好
宠物毛多家里怎么清理
什么是量子力学
吸尘器大概多少钱一台""",
    "hot": """戴森V15 Detect 无线吸尘器 ¥4299 月销3200 转化4.8% 佣金12%
石头H7 无线吸尘器 ¥2699 月销8900 转化5.6% 佣金18%
小米米家 无线吸尘器2 ¥899 月销21000 转化6.2% 佣金8%
追觅V16 无线吸尘器 ¥3299 月销5600 转化5.1% 佣金15%
科沃斯T20 扫地机器人 ¥3499 月销4100 转化4.3% 佣金20%""",
    "params": """吸力:150AW
续航:70分钟
重量:1.6kg
尘杯容量:0.6L
噪音:78dB
价格:2699元""",
    "competitors": """戴森V15 ¥4299 吸力230AW
追觅V16 ¥3299 吸力185AW
小米米家 ¥899 吸力120AW""",
    "comments": """这个多少钱啊
2699有点贵了吧
我家猫毛特别多能用吗
怎么下单
有优惠券吗
比戴森好吗
已拍
客服在吗
智商税吧这是
路过看看""",
    "stats": """吸尘器横评｜2699价位怎么选,12000,940,52,138000
宠物毛清洁实测,8500,710,61,164000
戴森vs石头对比,23000,1180,29,78000
开箱｜米家吸尘器2,5600,180,9,24000
吸尘器避坑指南,4100,520,44,71000""",
}


# ============================================================
# CLI
# ============================================================

# ============================================================
# 一句话直出：从自然语言里拆出参数，串起完整流水线
# ============================================================

# 人群线索：命中就把这几个字当受众
AUDIENCE_HINTS = [
    "有猫家庭", "养猫家庭", "有狗家庭", "养狗家庭", "宠物家庭",
    "有娃家庭", "母婴家庭", "租房", "学生党", "上班族", "上班",
    "小户型", "大户型", "老人", "孕妇", "健身", "开车", "车主",
]

# 人设线索
PERSONA_HINTS = [
    ("犀利避坑", ["避坑", "别买", "劝退", "踩坑", "缺点"]),
    ("专业拆解", ["拆解", "参数", "原理", "技术"]),
    ("理性测评", ["测评", "评测", "实测", "客观", "理性"]),
    ("亲和种草", ["种草", "分享", "推荐", "日常", "亲测"]),
]

# 价格：¥2699 / 2699元 / 2000-3000 档
PRICE_RE = [
    r"[¥￥]\s*(\d{2,6})",
    r"(\d{2,6})\s*(?:元|块)",
    r"(\d{2,6})\s*[-~到]\s*(\d{2,6})\s*(?:元|价位|档)",
]

# 从指令里剥掉的"意图词"，长词优先删，避免"参数拆解"被"拆解"打散
ASK_STOPWORDS = [
    "帮我给", "帮我", "帮忙", "给我", "请", "麻烦", "为", "给",
    "写一篇", "写个", "来一篇", "出一篇", "生成", "写", "出",
    "一篇", "测评", "评测", "实测", "种草", "文案", "内容", "带货",
    "参数拆解", "拆解", "避坑指南", "避坑", "选购指南", "种草分享",
    "关于", "针对于", "对于", "面向", "适合", "针对",
    "的", "文章", "图片", "，", ",", "。", "元", "块",
]


def parse_ask(text):
    """从一句中文指令里提取 商品/价格/人群/人设/角度。"""
    text = (text or "").strip()
    product, price, audience, persona, angle = "", "", "大众消费者", "理性测评", "清单推荐"

    # 价格
    for pat in PRICE_RE:
        m = re.search(pat, text)
        if m:
            price = m.group(0)
            break

    # 人群
    for h in AUDIENCE_HINTS:
        if h in text:
            audience = h
            break

    # 人设
    for name, kws in PERSONA_HINTS:
        if any(k in text for k in kws):
            persona = name
            break

    # 角度
    if any(k in text for k in ["对比", "横评", "区别"]):
        angle = "多品牌横评"
    elif any(k in text for k in ["避坑", "别买", "劝退"]):
        angle = "避坑指南"
    elif any(k in text for k in ["怎么选", "选购", "哪个"]):
        angle = "选购指南"

    # 商品：去掉指令性词语后的核心名词短语
    cleaned = text
    # 价格区间要先处理，避免被数字规则拆碎
    cleaned = re.sub(r"(\d{2,6})\s*[-~到]\s*(\d{2,6})\s*(?:元|价位|档)", " ", cleaned)
    cleaned = re.sub(r"[¥￥]?\s*\d{2,6}\s*(?:元|块)?", " ", cleaned)
    # 关键：按"最长的先删"排序，否则"参数拆解"会先被"拆解"打散
    for w in sorted(ASK_STOPWORDS, key=len, reverse=True):
        cleaned = cleaned.replace(w, " ")
    # 商品名通常紧跟在"写/生成"后面，取剩余最长片段
    parts = [p.strip() for p in re.split(r"\s+", cleaned) if len(p.strip()) >= 2]
    if parts:
        product = max(parts, key=len)
    if not product:
        product = text[:20] or "这款商品"

    # 型号补全：H7 / V15 / T20 这类型号常被空格切开，回原文找回来
    if re.search(r"[A-Za-z]\d*$", product) and product[-1].isalpha():
        m = re.search(re.escape(product) + r"\s*(\d+)", text)
        if m:
            product = product + m.group(1)

    return {
        "product": product,
        "price": price,
        "audience": audience,
        "persona": persona,
        "angle": angle,
    }


def category_commons(product):
    """没给参数时，按品类常识给 3 条优点，避免正文出现空白段落。"""
    p = product or ""
    table = [
        (("吸尘器", "除尘", "扫帚", "戴森", "追觅", "石头", "米家"), [
            "核心看吸力和续航，日常硬地板的差异没有标称数字那么大",
            "重量决定你愿不愿意天天拿起来用，1.6kg 以内明显更省力",
            "尘杯容量影响倒灰频率，0.5L 以上基本够一套房",
        ]),
        (("洗地机", "拖地"), [
            "干湿垃圾一次搞定，比「扫完再拖」省一半时间",
            "自清洁烘干是刚需，否则滚刷发臭是通病",
            "重量和回拉助力决定老人能不能用",
        ]),
        (("除螨仪", "除螨"), [
            "拍打频率比吸力更影响实际效果",
            "有线款吸力稳定，无线款胜在方便",
            "紫外灯只是辅助，别把它当主要卖点",
        ]),
        (("扫地机器人", "扫地机", "科沃斯", "云鲸"), [
            "导航方案决定会不会乱撞，激光导航是底线",
            "自清洁基站省事，但也要定期手洗基站",
            "越障能力和地毯识别影响实际覆盖率",
        ]),
        (("耳机", "耳机"), [
            "佩戴舒适度比参数更影响你每天用不用",
            "降噪看实际场景，通勤和办公室需求不一样",
            "续航要区分「开降噪」和「关降噪」两个数字",
        ]),
        (("护肤", "精华", "面霜"), [
            "成分浓度和配方体系比单一成分名更重要",
            "先小面积试用，敏感肌尤其要耐心",
            "功效型产品需要连续使用才有参考价值",
        ]),
    ]
    for keys, lines in table:
        if any(k in p for k in keys):
            return lines
    return [
        "同价位里核心功能不会拉开明显差距，选你更在意的那个点",
        "售后和配件供应，长期看比首购价格更影响体验",
        "先明确每周真实会用的场景，再决定要不要为多余功能付钱",
    ]


def run_ask(text):
    """一句话 → 完整流水线：拆参数 → 意向 → 选品 → 内容 → 合规。"""
    p = parse_ask(text)
    out = {"input": text, "parsed": p}

    # 用商品名反推几个可能的搜索词，做意向识别
    queries = "\n".join([
        f"{p['product']} 哪个牌子好",
        f"{p['product']} 怎么选",
        p["product"],
    ])
    try:
        out["1_intent"] = analyze_queries(queries)
    except Exception as e:
        out["1_intent"] = {"error": str(e)}

    try:
        out["4_content"] = generate_content(
            p["product"], p["price"], "", "", p["persona"], p["audience"], p["angle"]
        )
    except Exception as e:
        out["4_content"] = {"error": str(e)}

    content = out.get("4_content") or {}
    body = content.get("body") or ""
    out["6_compliance"] = check_compliance(body) if body else {
        "passed": None, "warnings": []}

    return out


def main():
    ap = argparse.ArgumentParser(description="带货 Agent 六能力引擎")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("intent", help="搜索电商意向识别")
    p1.add_argument("--input", required=True, help="每行一个搜索词；- 表示 stdin")

    p2 = sub.add_parser("hot", help="电商热品抓取与打分")
    p2.add_argument("--input", required=True)

    p3 = sub.add_parser("select", help="选品决策")
    p3.add_argument("--queries", required=True)
    p3.add_argument("--hot", required=True)
    p3.add_argument("--audience", default="大众消费者")
    p3.add_argument("--budget", default="0-99999")
    p3.add_argument("--min-rate", type=float, default=15)

    p4 = sub.add_parser("content", help="理性带货内容生成")
    p4.add_argument("--product", required=True)
    p4.add_argument("--price", default="")
    p4.add_argument("--params", default="")
    p4.add_argument("--competitors", default="")
    p4.add_argument("--persona", default="理性测评",
                    choices=list(STYLE_MAP.keys()))
    p4.add_argument("--audience", default="大众消费者")
    p4.add_argument("--angle", default="清单推荐")

    p5 = sub.add_parser("comment", help="评论区导购助手")
    p5.add_argument("--input", required=True)
    p5.add_argument("--product", default="这款")
    p5.add_argument("--price", default="")

    p6 = sub.add_parser("diagnose", help="带货归因诊断")
    p6.add_argument("--input", required=True)

    sub.add_parser("demo", help="用内置样例跑通全部六个能力")

    p7 = sub.add_parser("ask", help="一句话直出：自动拆参数并串起完整流水线")
    p7.add_argument("text", nargs="+", help='例如 "帮石头H7写一篇有猫家庭的测评"')

    args = ap.parse_args()

    if args.cmd == "intent":
        out = analyze_queries(read_text(args.input))
    elif args.cmd == "hot":
        out = parse_hot_products(read_text(args.input))
    elif args.cmd == "select":
        out = select_products(read_text(args.queries), read_text(args.hot),
                              args.audience, args.budget, args.min_rate)
    elif args.cmd == "content":
        out = generate_content(
            args.product, args.price, read_text(args.params) if args.params else "",
            read_text(args.competitors) if args.competitors else "",
            args.persona, args.audience, args.angle,
        )
    elif args.cmd == "comment":
        out = batch_comments(read_text(args.input), args.product, args.price)
    elif args.cmd == "diagnose":
        out = diagnose(read_text(args.input))
    elif args.cmd == "ask":
        out = run_ask(" ".join(args.text))
    else:  # demo
        out = {
            "1_intent": analyze_queries(DEMO["queries"]),
            "2_hot": parse_hot_products(DEMO["hot"]),
            "3_select": select_products(DEMO["queries"], DEMO["hot"], "有娃家庭", "1000-3500", 15),
            "4_content": generate_content("石头H7 无线吸尘器", "2699", DEMO["params"],
                                          DEMO["competitors"], "理性测评", "有娃家庭",
                                          "多品牌横评 + 参数表"),
            "5_comment": batch_comments(DEMO["comments"], "石头H7 无线吸尘器", "¥2699"),
            "6_diagnose": diagnose(DEMO["stats"]),
        }

    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
