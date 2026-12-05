"""DeepSeek 大模型客户端。

为什么单独一个模块：
六个 skill 都要调 LLM，但各写一遍 HTTP 请求必然出错、难维护。
这里统一处理——超时、重试、JSON 解析、失败降级。

设计原则：
1. 没有 key 时不能崩溃。整个平台要能"演示模式"跑起来，
   所以 key 缺失时抛 LLMUnavailable，调用方负责退回本地算法。
2. 只暴露两个函数：chat() 拿文本，chat_json() 拿结构化数据。
3. 不在这里做业务判断。这里只负责"把话说给模型听，把话带回来"。

配置项（环境变量，可写进 .env）：
    DEEPSEEK_API_KEY   必填。没配就降级为本地算法。
    DEEPSEEK_BASE_URL  默认 https://api.deepseek.com
    DEEPSEEK_MODEL     默认 deepseek-chat
    LLM_TIMEOUT        单次请求超时秒数，默认 60
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

import httpx


class LLMUnavailable(RuntimeError):
    """LLM 不可用。key 没配、网络不通、额度用完、连续重试失败都会抛这个。

    调用方拿到这个异常应该退回本地算法，而不是把错误甩给用户。
    """


# ---------- 配置 ----------

def _load_env_file() -> None:
    """读项目根目录的 .env。

    不引 python-dotenv，因为只需要支持 KEY=VALUE 这一种格式。
    已经存在的环境变量优先——这样部署到云平台时可以用平台注入的变量覆盖本地文件。
    """
    if os.environ.get("DEEPSEEK_API_KEY"):
        return

    # app/core/llm.py -> 上三层是项目根
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if not env_path.exists():
        return

    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file()


def settings() -> dict[str, Any]:
    return {
        "api_key": os.environ.get("DEEPSEEK_API_KEY", "").strip(),
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/"),
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "timeout": float(os.environ.get("LLM_TIMEOUT", "60")),
    }


def is_configured() -> bool:
    """key 有没有配。前端可以调这个决定要不要提示"演示模式"。"""
    return bool(settings()["api_key"])


# ---------- 核心调用 ----------

def chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.3,
    max_tokens: int = 2000,
    retries: int = 2,
    json_mode: bool = False,
) -> str:
    """调模型，返回文本。

    json_mode=True 时要求模型输出严格 JSON（DeepSeek 支持 response_format）。
    注意：json_mode 下模型仍可能返回带 ```json 包裹的内容，所以调用方
    应该用 chat_json 而不是自己解析。
    """
    cfg = settings()
    if not cfg["api_key"]:
        raise LLMUnavailable("没有配置 DEEPSEEK_API_KEY")

    body: dict[str, Any] = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }

    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=cfg["timeout"]) as client:
                resp = client.post(
                    f"{cfg['base_url']}/v1/chat/completions",
                    headers=headers,
                    json=body,
                )

            if resp.status_code == 401:
                raise LLMUnavailable("API Key 无效或已失效")
            if resp.status_code == 402:
                raise LLMUnavailable("账户余额不足")
            if resp.status_code == 429:
                # 限流，等一会儿再试
                if attempt < retries:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise LLMUnavailable("请求过于频繁，请稍后再试")
            if resp.status_code >= 500:
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise LLMUnavailable(f"模型服务异常（{resp.status_code}）")

            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"] or ""

        except LLMUnavailable:
            raise
        except httpx.TimeoutException as e:
            last_err = e
            if attempt < retries:
                continue
        except Exception as e:  # 网络、解析等
            last_err = e
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue

    raise LLMUnavailable(f"模型调用失败：{last_err}")


_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def chat_json(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 2000,
    retries: int = 2,
) -> Any:
    """调模型并解析 JSON。

    模型经常把 JSON 包在 ```json ... ``` 里，或者前后多说两句废话。
    这里做三重兜底：直接解析 → 去围栏解析 → 截取第一个 { 或 [ 到最后一个 } 或 ]。
    全都失败就再问一次，还不行就抛错让调用方降级。
    """
    for attempt in range(retries + 1):
        raw = chat(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            retries=1,
            json_mode=True,
        )
        parsed = _try_parse_json(raw)
        if parsed is not None:
            return parsed

        if attempt < retries:
            messages = messages + [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": "上面不是合法 JSON。请只输出合法 JSON，不要任何解释、不要 markdown 围栏。"},
            ]

    raise LLMUnavailable("模型多次返回非 JSON 内容")


def _try_parse_json(text: str) -> Any | None:
    if not text:
        return None

    candidates = [text.strip(), _JSON_FENCE.sub("", text).strip()]

    for c in list(candidates):
        try:
            return json.loads(c)
        except json.JSONDecodeError:
            pass

    # 退一步：从原文里找出最外层的 JSON 结构
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = text.find(open_ch)
        end = text.rfind(close_ch)
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                continue

    return None
