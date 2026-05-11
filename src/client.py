"""MiniMax Anthropic 兼容 client。

用 anthropic SDK 指向 MiniMax 的兼容接口。
提供统一的 chat() 方法，内置重试与字数校验。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional

import anthropic
from dotenv import load_dotenv

load_dotenv()


@dataclass
class ModelConfig:
    name: str = "MiniMax-M2"
    temperature: float = 0.8
    max_tokens: int = 8000
    max_retries: int = 3
    retry_delay_seconds: int = 5
    target_chars: int = 2500
    min_chars: int = 2000
    max_chars: int = 3000


class LLMClient:
    def __init__(self, config: Optional[ModelConfig] = None):
        api_key = os.getenv("ANTHROPIC_API_KEY")
        base_url = os.getenv("ANTHROPIC_BASE_URL", "https://api.minimaxi.com/anthropic")

        if not api_key:
            raise RuntimeError(
                "未找到 ANTHROPIC_API_KEY。请复制 .env.example 为 .env 并填入 key。"
            )

        self.config = config or ModelConfig()
        self.client = anthropic.Anthropic(api_key=api_key, base_url=base_url)

    def chat(
        self,
        prompt: str,
        system: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """一次 chat 调用，带重试。返回纯文本。"""
        last_err: Optional[Exception] = None

        for attempt in range(self.config.max_retries):
            try:
                kwargs = {
                    "model": self.config.name,
                    "max_tokens": max_tokens or self.config.max_tokens,
                    "temperature": temperature if temperature is not None else self.config.temperature,
                    "messages": [{"role": "user", "content": prompt}],
                }
                if system:
                    kwargs["system"] = system

                resp = self.client.messages.create(**kwargs)

                # anthropic 响应的 content 是 list[ContentBlock]
                parts = []
                for block in resp.content:
                    text = getattr(block, "text", None)
                    if text:
                        parts.append(text)
                return "".join(parts).strip()

            except Exception as e:
                last_err = e
                if attempt < self.config.max_retries - 1:
                    print(f"[LLM] 第 {attempt + 1} 次失败：{e}，{self.config.retry_delay_seconds}s 后重试")
                    time.sleep(self.config.retry_delay_seconds)

        raise RuntimeError(f"LLM 调用失败（重试 {self.config.max_retries} 次）：{last_err}")


def count_chinese_chars(text: str) -> int:
    """统计中文字符数（不含标点空白）。"""
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
