"""LLM Client — 双协议兼容（Anthropic / OpenAI）。

通过 .env 中的 API_PROTOCOL 字段自动选择 SDK：
- "anthropic": 用 anthropic SDK（适配 MiniMax、Claude 等 Anthropic Messages API 兼容接口）
- "openai":    用 openai SDK（适配 deepseek、moonshot、qwen、GLM、硅基流动等 ChatCompletion 接口）

切换服务商只需改 .env，代码无需修改。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional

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
    """统一 LLM 调用接口，内部根据 API_PROTOCOL 分发到不同 SDK。"""

    def __init__(self, config: Optional[ModelConfig] = None):
        self.config = config or ModelConfig()

        # 从环境变量读配置
        self.protocol = os.getenv("API_PROTOCOL", "anthropic").lower().strip()
        api_key = os.getenv("API_KEY") or os.getenv("ANTHROPIC_API_KEY")  # 兼容旧配置
        base_url = os.getenv("API_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL", "")
        model_env = os.getenv("MODEL")
        if model_env:
            self.config.name = model_env

        if not api_key:
            raise RuntimeError(
                "未找到 API_KEY（或 ANTHROPIC_API_KEY）。请复制 .env.example 为 .env 并填入 key。"
            )

        # 初始化对应 SDK client
        if self.protocol == "openai":
            import openai
            self._openai = openai.OpenAI(api_key=api_key, base_url=base_url or None)
            self._anthropic = None
        else:
            import anthropic
            self._anthropic = anthropic.Anthropic(api_key=api_key, base_url=base_url or None)
            self._openai = None

        print(f"[LLM] 协议={self.protocol} | 模型={self.config.name} | base_url={base_url or '(默认)'}")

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
                if self.protocol == "openai":
                    return self._call_openai(prompt, system, max_tokens, temperature)
                else:
                    return self._call_anthropic(prompt, system, max_tokens, temperature)
            except Exception as e:
                last_err = e
                if attempt < self.config.max_retries - 1:
                    wait = self.config.retry_delay_seconds
                    print(f"[LLM] 第 {attempt + 1} 次失败：{e}，{wait}s 后重试")
                    time.sleep(wait)

        raise RuntimeError(f"LLM 调用失败（重试 {self.config.max_retries} 次）：{last_err}")

    # ─── Anthropic ────────────────────────────────────────
    def _call_anthropic(
        self, prompt: str, system: Optional[str], max_tokens: Optional[int], temperature: Optional[float]
    ) -> str:
        kwargs = {
            "model": self.config.name,
            "max_tokens": max_tokens or self.config.max_tokens,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system

        resp = self._anthropic.messages.create(**kwargs)
        parts = []
        for block in resp.content:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
        return "".join(parts).strip()

    # ─── OpenAI ───────────────────────────────────────────
    def _call_openai(
        self, prompt: str, system: Optional[str], max_tokens: Optional[int], temperature: Optional[float]
    ) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = self._openai.chat.completions.create(
            model=self.config.name,
            messages=messages,
            max_tokens=max_tokens or self.config.max_tokens,
            temperature=temperature if temperature is not None else self.config.temperature,
        )
        return (resp.choices[0].message.content or "").strip()


def count_chinese_chars(text: str) -> int:
    """统计中文字符数（不含标点空白）。"""
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
