"""短信发送 —— 全平台唯一需要改动的接入口。

现在：DEV_ECHO_CODE = True，验证码直接显示在页面上，不发真实短信。
将来：拿到企业资质后，把 DEV_ECHO_CODE 改成 False，
      并在 _send_real_sms() 里填上阿里云/腾讯云的密钥。

为什么把这件事单独抽成一个文件？
因为"假验证码"和"真短信"的差异只应该存在于一个地方。
如果散落在各个接口里，将来上线时你会漏掉某一处。
"""

import os

# 环境变量 SMS_DEV 为 "0" 时走真实短信，否则走开发模式
DEV_ECHO_CODE = os.getenv("SMS_DEV", "1") != "0"


def send_sms(phone: str, code: str) -> None:
    """发送验证码。开发模式只打印，生产模式调真实服务。"""
    if DEV_ECHO_CODE:
        print(f"[DEV] 验证码 {code} → {phone}（开发模式，未真实发送）")
        return

    _send_real_sms(phone, code)


def _send_real_sms(phone: str, code: str) -> None:
    """真实发送。上线前在这里接入短信服务商。

    以阿里云短信为例（需要企业资质，签名和模板都要先报备审核）：

        from alibabacloud_dysmsapi20170525.client import Client
        from alibabacloud_dysmsapi20170525 import models as sms_models

        client = Client(config)
        req = sms_models.SendSmsRequest(
            phone_numbers=phone,
            sign_name="你的签名",          # 报备通过的名字
            template_code="SMS_123456",    # 报备通过的模板
            template_param=f'{{"code":"{code}"}}',
        )
        resp = client.send_sms(req)
        if resp.body.code != "OK":
            raise RuntimeError(f"短信发送失败：{resp.body.message}")

    腾讯云类似，用 tencentcloud-sdk-python 的 sms 模块。

    没有企业资质时的替代方案：
    - 用邮箱验证码（免费，SMTP 就能发）
    - 用企业微信/钉钉内部登录
    - 继续用开发模式，但限制注册（只给已有客户开账号）
    """
    raise NotImplementedError(
        "尚未接入短信服务商。请参考本函数注释接入，或把 SMS_DEV 保持为 1 使用开发模式。"
    )
