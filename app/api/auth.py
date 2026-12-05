"""登录 —— 手机验证码。

【重要：验证码现在是"假"的】
真发短信需要企业资质 + 短信平台签名报备，个人开发者办不下来。
所以开发阶段验证码直接返回给前端显示（同时打印到后端控制台）。

上线前要做的只有一件事：实现 app/core/sms.py 里的 send_sms()。
其他地方一行都不用改。
"""

import random
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import db
from app.core.sms import DEV_ECHO_CODE, send_sms

router = APIRouter()


class SendCodeIn(BaseModel):
    phone: str


class VerifyIn(BaseModel):
    phone: str
    code: str


def _norm_phone(phone: str) -> str:
    """去掉空格和横杠，校验是 11 位国内手机号。"""
    p = phone.replace(" ", "").replace("-", "").strip()
    if not (p.isdigit() and len(p) == 11 and p.startswith("1")):
        raise HTTPException(400, "手机号格式不对，应该是 11 位数字")
    return p


@router.post("/send-code")
def send_code(payload: SendCodeIn) -> dict:
    """生成验证码并存起来，5 分钟内有效。"""
    phone = _norm_phone(payload.phone)
    code = f"{random.randint(0, 999999):06d}"
    expires = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")

    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO sms_codes (phone, code, expires_at) VALUES (?, ?, ?) "
            "ON CONFLICT(phone) DO UPDATE SET code=excluded.code, expires_at=excluded.expires_at",
            (phone, code, expires),
        )

    send_sms(phone, code)

    result = {"ok": True, "message": "验证码已发送"}
    if DEV_ECHO_CODE:
        # 开发期直接把码返回给页面，省得去翻控制台
        result["dev_code"] = code
        result["notice"] = "开发模式：验证码直接显示，上线后改为短信发送"
    return result


@router.post("/verify")
def verify(payload: VerifyIn) -> dict:
    """核对验证码。第一次登录的人自动建档。"""
    phone = _norm_phone(payload.phone)

    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT code, expires_at FROM sms_codes WHERE phone = ?", (phone,)
        ).fetchone()

        if not row:
            raise HTTPException(400, "请先获取验证码")
        if row["code"] != payload.code.strip():
            raise HTTPException(400, "验证码不对")
        if datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S") < datetime.now():
            raise HTTPException(400, "验证码已过期，请重新获取")

        # 用完即弃，防止重复使用
        conn.execute("DELETE FROM sms_codes WHERE phone = ?", (phone,))

        user = conn.execute(
            "SELECT id, tenant_id, phone, display_name, role FROM users WHERE phone = ?",
            (phone,),
        ).fetchone()

        if user is None:
            # 新用户：建一个专属 tenant，避免所有人都挤进同一个空间
            cur = conn.execute(
                "INSERT INTO tenants (name, plan) VALUES (?, ?)",
                (f"个人空间 {phone[-4:]}", "free"),
            )
            tenant_id = cur.lastrowid
            cur = conn.execute(
                "INSERT INTO users (tenant_id, phone, display_name, role) VALUES (?, ?, ?, ?)",
                (tenant_id, phone, f"用户{phone[-4:]}", "owner"),
            )
            user_id = cur.lastrowid
            user = {
                "id": user_id,
                "tenant_id": tenant_id,
                "phone": phone,
                "display_name": f"用户{phone[-4:]}",
                "role": "owner",
            }

        return {"ok": True, "user": dict(user)}
