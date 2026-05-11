"""分析器：读参考小说，提取抽象骨架。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from .client import LLMClient
from .utils import extract_json, fill_template, load_prompt, save_cache


def analyze_reference(reference_path: str, client: LLMClient) -> Dict[str, Any]:
    """读参考小说 -> 调 LLM -> 提取抽象模板 -> 存到 cache/skeleton.json。"""
    path = Path(reference_path)
    if not path.exists():
        raise FileNotFoundError(f"参考文件不存在: {reference_path}")

    text = path.read_text(encoding="utf-8")
    print(f"[analyze] 读取参考小说: {path.name} ({len(text)} 字符)")

    template = load_prompt("analyze")
    prompt = fill_template(template, {"REFERENCE_TEXT": text})

    print("[analyze] 调用 LLM 提取骨架...")
    response = client.chat(prompt, max_tokens=6000, temperature=0.3)

    skeleton = extract_json(response)
    save_path = save_cache("skeleton.json", skeleton)
    print(f"[analyze] 骨架已保存: {save_path}")

    chapters = skeleton.get("chapter_skeleton", [])
    print(f"[analyze] 共提取 {len(chapters)} 章骨架")
    print(f"[analyze] 题材: {skeleton.get('genre', 'N/A')}")
    print(f"[analyze] 核心套路: {skeleton.get('core_pattern', 'N/A')}")

    return skeleton
