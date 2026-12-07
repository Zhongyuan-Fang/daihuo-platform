"""带货 Agent 平台 —— 应用入口。

启动方式：
    uvicorn app.main:app --reload --port 8000

这个文件只做三件事：
1. 创建 FastAPI 应用
2. 把路由挂上去（/api/* 是接口，/ 是网页）
3. 启动时准备数据库
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import (admin, auth, content, dashboard, intent, plan, products,
                     select, stats)
from app.core import db

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="带货 Agent 平台",
    description="选品 · 内容 · 评论 · 归因，六个能力一体化",
    version="0.1.0",
)


@app.on_event("startup")
def _startup() -> None:
    """应用启动时建表。SQLite 会自动创建数据库文件。"""
    db.init_db()


# 模块导入时也建一次表。
# 为什么不只靠 startup？因为 startup 只在真正启动服务器时触发，
# 测试环境、以及某些部署方式（如部分 Serverless 冷启动）可能跳过它。
# init_db() 是幂等的，重复调用没有副作用。
db.init_db()


# ---- API 路由 ----
app.include_router(auth.router, prefix="/api/auth", tags=["登录"])
app.include_router(intent.router, prefix="/api/intent", tags=["搜索意向"])
app.include_router(plan.router, prefix="/api/plan", tags=["完整方案"])
app.include_router(products.router, prefix="/api/products", tags=["商品"])
app.include_router(select.router, prefix="/api/select", tags=["选品"])
app.include_router(content.router, prefix="/api/content", tags=["内容"])
app.include_router(stats.router, prefix="/api/stats", tags=["数据"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["我的数据"])
app.include_router(admin.router, prefix="/api/admin", tags=["管理员后台"])


@app.get("/api/health")
def health() -> dict:
    """健康检查。部署后用它确认服务活着。"""
    return {"status": "ok", "version": app.version}


# ---- 网页静态资源 ----
# 必须放在最后，否则会拦截上面的 /api 路由
class NoCacheStatic(StaticFiles):
    """静态文件禁用浏览器缓存。

    为什么需要：改了 html/js 重新部署后，浏览器会继续用本地缓存的老文件，
    表现就是"代码明明更新了，打开还是旧界面"。开发阶段频繁改前端，
    每次都让人手动清缓存不现实，直接在响应头里禁掉。
    """

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp


app.mount("/", NoCacheStatic(directory=BASE_DIR / "web" / "static", html=True), name="web")
