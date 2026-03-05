"""Foundation Model API client using OpenAI-compatible interface."""

import json
from typing import Optional

import aiohttp

from server.config import get_oauth_token, get_workspace_host, FOUNDATION_MODEL


class FunctionCall:
    """Wrapper for function call dict to allow attribute access."""
    def __init__(self, func_dict: dict):
        self.name = func_dict.get("name", "")
        self.arguments = func_dict.get("arguments", "{}")

    def parsed_arguments(self) -> dict:
        if isinstance(self.arguments, str):
            return json.loads(self.arguments)
        return self.arguments


class ToolCall:
    """Wrapper for tool_call dict to allow attribute access."""
    def __init__(self, tc_dict: dict):
        self.id = tc_dict.get("id", "")
        self.type = tc_dict.get("type", "function")
        self.function = FunctionCall(tc_dict.get("function", {}))


class ResponseMessage:
    """Wrapper for response message dict."""
    def __init__(self, msg: dict):
        self.role = msg.get("role", "assistant")
        self.content = msg.get("content", "")
        raw_tool_calls = msg.get("tool_calls")
        if raw_tool_calls:
            self.tool_calls = [ToolCall(tc) for tc in raw_tool_calls]
        else:
            self.tool_calls = None


async def call_llm(
    messages: list[dict],
    tools: Optional[list[dict]] = None,
    model: str = FOUNDATION_MODEL,
    max_tokens: int = 4096,
    temperature: float = 0.7,
) -> ResponseMessage:
    """Call Foundation Model API and return wrapped response."""
    host = get_workspace_host()
    token = get_oauth_token()
    url = f"{host}/serving-endpoints/{model}/invocations"

    payload = {
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, headers=headers) as response:
            if response.status != 200:
                error_text = await response.text()
                raise Exception(f"LLM API error ({response.status}): {error_text}")
            data = await response.json()

    choice = data["choices"][0]
    return ResponseMessage(choice["message"])


async def call_llm_simple(
    messages: list[dict],
    model: str = FOUNDATION_MODEL,
    max_tokens: int = 4096,
    temperature: float = 0.7,
) -> str:
    """Simple call that returns just the content string."""
    msg = await call_llm(messages, model=model, max_tokens=max_tokens, temperature=temperature)
    return msg.content or ""
