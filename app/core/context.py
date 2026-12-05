"""当前用户上下文 —— 让接口知道"是谁在调用"。

简化设计：前端登录后把 user 存在 localStorage，
每次请求带上 X-User-Id 头。后端从这里取。

【这不是安全方案，是记账方案】
真正的做法是 JWT 签名，防止有人伪造 user_id。
对当前阶段（个人版、只有你自己运营）先够用。
上线收到付费用户后，必须换成签名 token，我在 README 里标了 TODO。
"""

from typing import Optional

from fastapi import Header

from app.core import db


def current_user(x_user_id: Optional[str] = Header(default=None)) -> Optional[int]:
    """从请求头取用户 id。取不到就返回 None（匿名）。"""
    if not x_user_id:
        return None
    try:
        return int(x_user_id)
    except (TypeError, ValueError):
        return None


def log_activity(user_id: Optional[int], capability: str, summary: str = "") -> None:
    """记一笔操作流水。后台的"功能使用排行"就靠这个。"""
    try:
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO activity_log (user_id, capability, summary) VALUES (?, ?, ?)",
                (user_id, capability, summary[:200]),
            )
    except Exception:
        # 日志失败不能影响主流程
        pass
