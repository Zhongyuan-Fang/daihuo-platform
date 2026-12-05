---
title: 带货 Agent 平台
emoji: 🛒
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# 带货 Agent 平台

一句话：**给个人带货人用的 AI 副驾**——从"找需求"到"复盘"的完整闭环，六个能力全部接了大模型。

---

## 这六个能力解决什么问题

| # | 能力 | 解决的问题 | 典型场景 |
|---|---|---|---|
| ① | 搜索电商意向识别 | 一堆搜索词里，哪些是真的想买 | 把 100 个词丢进去，挑出 20 个强意向词做内容 |
| ② | 电商热需求抓取 | 现在什么品类在涨 | 输入「吸尘器」，看近期的细分需求和内容角度 |
| ③ | 选品决策 | 这个品值不值得带 | 结合需求、佣金、价格、口碑，排出优先级 |
| ④ | 理性带货内容生成 | 稿子写不出来 | 输入参数，生成不吹不黑的测评长文；也支持一句话直出 |
| ⑤ | 评论区导购助手 | 评论回不过来 | 自动分类 + 给出可直接复制的话术 |
| ⑥ | 带货归因诊断 | 数据不好看，但不知道卡在哪 | 算出瓶颈环节，给出可执行的优化动作 |

① 到 ⑤ 在**创作者台**用，⑥ 在创作者台和**运营后台**都能用（同一套诊断逻辑，一个看自己、一个看全盘）。

---

## 快速跑起来

需要 Python 3.10 以上。

```bash
# 1. 装依赖
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 配大模型 Key（不配也能跑，但会退化成本地规则）
cp .env.example .env
#   然后编辑 .env，填上 DEEPSEEK_API_KEY

# 3. 启动
uvicorn app.main:app --reload --port 8000

# 4. 打开浏览器
open http://127.0.0.1:8000
```

想先看看有数据长什么样：

```bash
python seed_demo.py
```

会往数据库里灌一批演示数据，登录后「我的数据」页就能看到完整看板。

---

## 目录结构

```
app/
  main.py            入口：挂路由、建表、托管静态页
  api/               每个能力一个文件，一个文件对应一组接口
    intent.py          ① 搜索意向
    products.py        ② 热需求抓取 / 商品打分
    select.py          ③ 选品决策
    content.py         ④ 内容生成 + ⑤ 评论回复
    stats.py           数据录入
    dashboard.py       创作者看板 + 我的归因诊断
    admin.py           运营后台 + 全局归因诊断
    auth.py            手机号登录
  core/
    llm.py             大模型客户端（超时/重试/JSON 解析/降级都在这）
    *_llm.py           每个能力的 AI 版，规则版在 engine.py
    engine.py          纯规则算法，AI 不可用时的兜底
    db.py              SQLite 建表与连接
  web/static/          前端（原生 HTML/CSS/JS，没有构建步骤）
data/                  数据库文件所在目录（不进 Git）
```

**为什么每个能力都有两套实现？**
因为演示时不能因为断网或额度用完就白屏。`*_llm.py` 优先调模型，模型不可用时自动退回 `engine.py` 的规则算法，页面上会标出当前是「AI」还是「规则」。

### 内容生成支持两种用法

**方式一：一句话直出（最简单）**
在「生成测评稿」页直接输入：

```
帮我给石头H7 2699元写一篇有猫家庭的避坑测评
```

AI 自动识别商品、价格、人群、写作风格，生成完整稿件。如果模型自己写出极限词，系统会**自动改写**，直到合规。如果用户没给具体参数，系统不会编造数字，而是写成「官方页面该核对哪几项」的选购方法。

**方式二：填参数生成（更精准）**
把商品参数、竞品写清楚，生成的正文会直接用你提供的数据，并给出参数解读、对比表、优缺点和不适合人群。

---

## 用到的技术

- **后端**：FastAPI + uvicorn
- **数据库**：SQLite（一个文件，不用装服务）
- **前端**：原生 JS，无框架、无构建步骤，改完刷新就能看
- **大模型**：DeepSeek（OpenAI 兼容接口），可换成任何兼容的服务

---

## 部署

### 方式一：Render（最省事）

1. 把仓库推到 GitHub
2. Render 新建 Web Service，连上这个仓库
3. 启动命令填：`uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. 环境变量里加上 `DEEPSEEK_API_KEY`、`ADMIN_PASSWORD`

> 免费版会休眠，且不保留磁盘——数据库每次重启会重置。演示够用，长期用建议方式二。

### 方式二：Fly.io（数据不丢）

仓库里已经放了 `fly.toml`。挂一个 volume 到 `/data`，再把 `DB_PATH=/data/platform.db` 设上就行。

### 方式三：Docker

```bash
docker build -t daihuo-platform .
docker run -p 8000:8000 \
  -e DEEPSEEK_API_KEY=你的key \
  -e ADMIN_PASSWORD=你的后台密码 \
  -v $(pwd)/data:/app/data \
  daihuo-platform
```

---

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 建议填 | 不填则所有 AI 能力退回规则算法 |
| `DEEPSEEK_BASE_URL` | 否 | 默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 否 | 默认 `deepseek-chat` |
| `DB_PATH` | 否 | 数据库文件位置，部署时指向持久化磁盘 |
| `ADMIN_PASSWORD` | 部署时必填 | 运营后台密码，默认 `admin2026` |
| `SMS_DEV` | 否 | 设为 `0` 走真实短信，默认开发模式（验证码直接返回） |

---

## 注意事项

- 评论回复和内容生成会做**极限词检查**，命中会标红提醒。这是为了避免"最好""第一""根治"这类违规表述，不代表内容一定合规，发布前仍需自己过一遍。
- 热需求数据来自公开的搜索建议接口，反映的是**搜索热度**，不是实际销量。
- 归因诊断的基线（CTR 7.1%、CVR 4.2%）是按通用带货内容估的经验值，实际用的时候建议按自己的账号历史数据调整。

---

## License

MIT
