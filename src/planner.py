"""规划器：基于骨架 + 用户主题，生成全新原创大纲。"""
from __future__ import annotations

import json
from typing import Any, Dict

from .client import LLMClient
from .utils import extract_json, fill_template, load_cache, load_prompt, save_cache


def plan_outline(theme: str, twist: str, client: LLMClient) -> Dict[str, Any]:
    """基于 cache/skeleton.json 生成新作大纲，存到 cache/outline.json。"""
    skeleton = load_cache("skeleton.json")
    if skeleton is None:
        raise RuntimeError("未找到 cache/skeleton.json。请先运行 analyze 命令。")

    skeleton_str = json.dumps(skeleton, ensure_ascii=False, indent=2)
    template = load_prompt("outline")
    prompt = fill_template(template, {
        "SKELETON_JSON": skeleton_str,
        "THEME": theme,
        "TWIST": twist or "（用户未指定额外创新点，请自由发挥在微创新边界内）",
    })

    print(f"[plan] 主题: {theme}")
    print(f"[plan] 扭转点: {twist or '（无）'}")
    print("[plan] 调用 LLM 生成大纲...")

    response = client.chat(prompt, max_tokens=6000, temperature=0.9)
    outline = extract_json(response)

    save_path = save_cache("outline.json", outline)
    print(f"[plan] 大纲已保存: {save_path}")

    print(f"[plan] 新作标题: 《{outline.get('title', 'N/A')}》")
    print(f"[plan] 一句话: {outline.get('one_line_pitch', 'N/A')}")
    print(f"[plan] 共 {len(outline.get('chapters', []))} 章")

    return outline
