"""写手：按大纲生成导语 + 逐节正文，结构严格对齐原作（导语 + 01/02/03）。

特性：
- 全文强制第一人称
- 节编号用两位数字 (01, 02, 03...)
- 每节带字数校验 + 结尾检测 + 自动重写
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .client import LLMClient, count_chinese_chars
from .ending_check import check_ending, format_issues, has_hard_issues
from .utils import ROOT, fill_template, load_cache, load_prompt


def _format_char(role: Dict[str, Any]) -> str:
    parts = []
    for k in ("name", "age", "identity", "goal", "flaw", "relationship", "motive", "method"):
        if k in role and role[k]:
            parts.append(f"{k}={role[k]}")
    return "; ".join(parts)


def _summarize_previous(previous_sections: List[str], max_chars: int = 400) -> str:
    """粗暴提取上一节最后几段作为前情。"""
    if not previous_sections:
        return "（这是第一节，前面是导语已呈现的内容）"
    last = previous_sections[-1]
    paras = [p.strip() for p in last.split("\n\n") if p.strip()]
    tail = "\n\n".join(paras[-3:])
    return tail[-max_chars:] if len(tail) > max_chars else tail


def _strip_markdown_headers(text: str) -> str:
    """去掉 LLM 可能误加的 ## 第X章 / # 标题 等 markdown 标题符号。"""
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.lstrip()
        # 去掉 # / ## / ### 开头的标题行（保留普通正文）
        if stripped.startswith("#"):
            # 尝试提取标题里的编号 (如 "## 第3章 XXX" -> 跳过)
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def _ensure_number_label(text: str, number_label: str) -> str:
    """确保正文第一行就是两位数字编号 (01, 02...)。"""
    text = _strip_markdown_headers(text)
    lines = text.split("\n")
    # 找第一个非空行
    first_idx = next((i for i, l in enumerate(lines) if l.strip()), 0)
    first = lines[first_idx].strip()

    # 如果第一行已经是编号，保留
    if re.fullmatch(r"\d{1,2}", first):
        # 规范成两位数字
        lines[first_idx] = number_label
        return "\n".join(lines).lstrip()

    # 否则加到最前
    return f"{number_label}\n\n{text}"


def _build_lead_in_prompt(outline: Dict[str, Any]) -> str:
    template = load_prompt("write_lead_in")
    lead = outline.get("lead_in", {})
    hook_lines = lead.get("hook_lines", [])
    hook_text = "\n".join(f"  {i+1}. {h}" for i, h in enumerate(hook_lines))
    return fill_template(template, {
        "TARGET_CHARS": str(lead.get("target_chars", 200)),
        "PROTAGONIST": _format_char(outline.get("protagonist", {})),
        "ANTAGONIST": _format_char(outline.get("antagonist", {})),
        "CHEAT": json.dumps(outline.get("cheat", {}), ensure_ascii=False),
        "SETTING": outline.get("setting", ""),
        "HOOK_LINES": hook_text or "  （按模板 5 行结构自行原创）",
        "ENDING_FEEL": lead.get("ending_feel", "戛然而止，不解释"),
    })


def _build_section_prompt(
    section: Dict[str, Any],
    outline: Dict[str, Any],
    previous_summary: str,
) -> str:
    template = load_prompt("write_section")
    beats_text = "\n".join(f"  - {b}" for b in section.get("beats", []))
    n = section.get("n", 1)
    number_label = section.get("number_label") or f"{n:02d}"
    return fill_template(template, {
        "SECTION_N": str(n),
        "NUMBER_LABEL": number_label,
        "TARGET_CHARS": str(section.get("target_chars", 2500)),
        "ENDING_TYPE": section.get("ending_type", "场景定格"),
        "ENDING_HINT": section.get("ending_hint", ""),
        "PROTAGONIST": _format_char(outline.get("protagonist", {})),
        "ANTAGONIST": _format_char(outline.get("antagonist", {})),
        "CHEAT": json.dumps(outline.get("cheat", {}), ensure_ascii=False),
        "SETTING": outline.get("setting", ""),
        "FUNCTION": section.get("function", ""),
        "BEATS": beats_text,
        "PREVIOUS_SUMMARY": previous_summary,
    })


def write_lead_in(
    outline: Dict[str, Any],
    client: LLMClient,
    config: Dict[str, Any],
) -> str:
    """写导语。"""
    print("\n[write] === 导语 ===")
    prompt = _build_lead_in_prompt(outline)
    text = client.chat(prompt, max_tokens=1500, temperature=config["model"]["temperature"])
    text = _strip_markdown_headers(text)
    cn = count_chinese_chars(text)
    print(f"[write] 导语 {cn} 中文字符")

    out_dir = ROOT / config["paths"]["output_dir"]
    out_dir.mkdir(exist_ok=True)
    (out_dir / "lead_in.md").write_text(text, encoding="utf-8")
    return text


def write_section(
    section: Dict[str, Any],
    outline: Dict[str, Any],
    previous_sections: List[str],
    client: LLMClient,
    config: Dict[str, Any],
) -> str:
    n = section.get("n", 1)
    number_label = section.get("number_label") or f"{n:02d}"
    print(f"\n[write] === 节 {number_label} ===")

    prev = _summarize_previous(previous_sections)
    prompt = _build_section_prompt(section, outline, prev)

    model_cfg = config["model"]
    min_chars = model_cfg["min_chars_per_call"]
    max_chars = model_cfg["max_chars_per_call"]

    # 初稿
    text = client.chat(prompt, max_tokens=model_cfg["max_tokens"])
    text = _ensure_number_label(text, number_label)
    cn = count_chinese_chars(text)
    print(f"[write] 初稿 {cn} 中文字符")

    # 字数不够就扩写
    if cn < min_chars * 0.7:
        print(f"[write] 字数不足 {min_chars}（当前 {cn}），要求扩写...")
        continue_prompt = (
            f"下面是你刚写的第 {number_label} 节，字数不够（当前 {cn}，要求 {min_chars}-{max_chars}）。\n"
            f"请扩写到目标字数，**严格保持**：\n"
            f"- 第一行仍是 `{number_label}` 编号\n"
            f"- 全文第一人称\n"
            f"- 结尾守则（禁总结、禁抒情、禁解释）\n"
            f"直接输出完整正文：\n\n---\n\n{text}"
        )
        text = client.chat(continue_prompt, max_tokens=model_cfg["max_tokens"])
        text = _ensure_number_label(text, number_label)
        cn = count_chinese_chars(text)
        print(f"[write] 扩写后 {cn} 中文字符")

    # 结尾检测
    issues = check_ending(text)
    if issues:
        print(f"[write] 结尾问题 {len(issues)} 处:")
        print(format_issues(issues))
        if has_hard_issues(issues):
            print("[write] 触发自动重写结尾...")
            rewrite_tmpl = load_prompt("rewrite_ending")
            rewrite_prompt = fill_template(rewrite_tmpl, {
                "REASON": format_issues(issues),
                "ENDING_TYPE": section.get("ending_type", "场景定格"),
                "ENDING_HINT": section.get("ending_hint", ""),
                "ORIGINAL_TEXT": text,
            })
            text = client.chat(rewrite_prompt, max_tokens=model_cfg["max_tokens"])
            text = _ensure_number_label(text, number_label)
            cn = count_chinese_chars(text)
            issues2 = check_ending(text)
            if has_hard_issues(issues2):
                print(f"[write] 警告：重写后仍有问题\n{format_issues(issues2)}")
            else:
                print("[write] 重写后结尾通过")
    else:
        print("[write] 结尾检测通过")

    # 落盘
    out_dir = ROOT / config["paths"]["output_dir"]
    out_dir.mkdir(exist_ok=True)
    section_file = out_dir / f"section_{number_label}.md"
    section_file.write_text(text, encoding="utf-8")
    print(f"[write] 已保存: {section_file}  ({cn} 中文字)")

    return text


def write_all(client: LLMClient, config: Dict[str, Any], only_section: Optional[int] = None) -> None:
    outline = load_cache("outline.json")
    if outline is None:
        raise RuntimeError("未找到 cache/outline.json。请先运行 plan 命令。")

    # 兼容老 key：优先用 sections，退回 chapters
    sections = outline.get("sections") or outline.get("chapters") or []
    if not sections:
        raise RuntimeError("大纲里没有节（sections / chapters 都为空）。")

    # === 先写导语 ===
    lead_in_text = ""
    if only_section is None and outline.get("lead_in"):
        lead_in_text = write_lead_in(outline, client, config)

    # === 逐节写 ===
    previous: List[str] = []
    for sec in sections:
        n = sec.get("n")
        if only_section is not None and n != only_section:
            continue
        text = write_section(sec, outline, previous, client, config)
        previous.append(text)

    # === 合并全书（导语 + 正文 + 01/02/03...）===
    if only_section is None:
        out_dir = ROOT / config["paths"]["output_dir"]
        title = outline.get("title", "新作")
        pitch = outline.get("one_line_pitch", "")

        parts = [f"# {title}"]
        if pitch:
            parts.append(f"> {pitch}")
        parts.append("")
        if lead_in_text:
            parts.append(lead_in_text)
            parts.append("")
        for sec_text in previous:
            parts.append(sec_text)
            parts.append("")

        full = out_dir / "full_novel.md"
        full.write_text("\n".join(parts).strip() + "\n", encoding="utf-8")
        print(f"\n[write] 全书合并: {full}")
