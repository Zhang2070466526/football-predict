"""LLM 调用封装（DeepSeek OpenAI 兼容接口），支持函数调用与流式输出。"""
from __future__ import annotations

import json
from typing import Any, Iterator

import httpx

from app.core.config import get_settings
from app.core.http import HttpClient


def _payload(messages: list[dict], tools: list[dict] | None, temperature: float, stream: bool) -> dict:
    """构造请求体。"""
    p: dict[str, Any] = {"model": get_settings().llm_model, "messages": messages, "temperature": temperature}
    if tools:
        p["tools"] = tools
    if stream:
        p["stream"] = True
    return p


def _headers() -> dict:
    s = get_settings()
    if not s.llm_api_key:
        raise RuntimeError("未配置 LLM_API_KEY，请在 .env 中填写")
    return {"Authorization": f"Bearer {s.llm_api_key}"}


def _url() -> str:
    return f"{get_settings().llm_base_url.rstrip('/')}/chat/completions"


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.3) -> dict[str, Any]:
    """调用 LLM，返回完整响应 dict。

    参数：
    - messages: 对话消息列表
    - tools: 函数调用工具定义（OpenAI 格式），None 表示纯对话
    - temperature: 采样温度

    返回：完整响应，含 choices[0].message 的 content 与 tool_calls
    """
    return HttpClient().post_json(_url(), json=_payload(messages, tools, temperature, False), headers=_headers())


def chat_stream(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.3) -> Iterator[dict]:
    """流式调用 LLM，逐个 yield 增量 delta（含 content 或 tool_calls）。

    参数：
    - messages: 对话消息列表
    - tools: 函数调用工具定义
    - temperature: 采样温度
    """
    with httpx.stream(
        "POST", _url(), json=_payload(messages, tools, temperature, True), headers=_headers(), timeout=120
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                yield json.loads(data)["choices"][0]["delta"]
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
