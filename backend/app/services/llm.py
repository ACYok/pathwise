import json
import re
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.core.config import settings

client = AsyncOpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)


async def chat_stream(messages: list[dict], temperature: float = 0.7, max_tokens: int = 2048) -> AsyncIterator[str]:
    """流式对话，逐 token 返回文本"""
    response = await client.chat.completions.create(
        model="deepseek-chat",
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    async for chunk in response:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


async def chat(messages: list[dict], temperature: float = 0.7, max_tokens: int = 2048) -> str:
    """同步对话，返回完整文本"""
    response = await client.chat.completions.create(
        model="deepseek-chat",
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stream=False,
    )
    return response.choices[0].message.content or ""


async def extract_json(prompt: str, temperature: float = 0.1) -> dict:
    """结构化抽取，返回 JSON dict"""
    response = await client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=2048,
        stream=False,
    )
    text = response.choices[0].message.content or ""
    # 尝试从 markdown 代码块或直接文本中提取 JSON
    json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if json_match:
        text = json_match.group(1)
    return json.loads(text)
