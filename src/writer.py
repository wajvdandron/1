"""写手：按大纲逐节生成，带字数控制 + 结尾检测 + 自动重写。"""
from __future__ import annotations

import json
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


def _summarize_previous(previous_chapters: List[str], max_chars: int = 400) -> str:
    """把之前章节用粗暴的方式提取最后几段作为前情。"""
    if not previous_chapters:
        return "（这是第一章，无前情）"
    last = previous_chapters[-1]
    paras = [p.strip() for p in last.split("\n\n") if p.strip()]
    tail = "\n\n".join(paras[-3:])
    return tail[-max_chars:] if len(tail) > max_chars else tail


def _build_prompt(
    template: str,
    chapter: Dict[str, Any],
    outline: Dict[str, Any],
    previous_summary: str,
) -> str:
    beats_text = "\n".join(f"  - {b}" for b in chapter.get("beats", []))
    return fill_template(template, {
        "CHAPTER_N": str(chapter.get("n", "?")),
        "CHAPTER_TITLE": chapter.get("title", ""),
        "TARGET_CHARS": str(chapter.get("target_chars", 2500)),
        "ENDING_TYPE": chapter.get("ending_type", "场景定格"),
        "ENDING_HINT": chapter.get("ending_hint", ""),
        "PROTAGONIST": _format_char(outline.get("protagonist", {})),
        "ANTAGONIST": _format_char(outline.get("antagonist", {})),
        "CHEAT": json.dumps(outline.get("cheat", {}), ensure_ascii=False),
        "SETTING": outline.get("setting", ""),
        "FUNCTION": chapter.get("function", ""),
        "BEATS": beats_text,
        "PREVIOUS_SUMMARY": previous_summary,
    })


def write_chapter(
    chapter: Dict[str, Any],
    outline: Dict[str, Any],
    previous_chapters: List[str],
    client: LLMClient,
    config: Dict[str, Any],
) -> str:
    """写一章，带字数校验和结尾检测。失败会自动重试/重写。"""
    n = chapter.get("n", "?")
    title = chapter.get("title", "")
    print(f"\n[write] === 第 {n} 章《{title}》===")

    template = load_prompt("write_section")
    previous_summary = _summarize_previous(previous_chapters)
    prompt = _build_prompt(template, chapter, outline, previous_summary)

    model_cfg = config["model"]
    min_chars = model_cfg["min_chars_per_call"]
    max_chars = model_cfg["max_chars_per_call"]

    # 第一次生成
    text = client.chat(prompt, max_tokens=model_cfg["max_tokens"])
    cn_count = count_chinese_chars(text)
    print(f"[write] 初稿 {cn_count} 中文字符")

    # 字数检查：太短就补写，太长就截（太长通常 LLM 自己会停）
    if cn_count < min_chars * 0.7:
        print(f"[write] 字数不足 {min_chars}，要求续写...")
        continue_prompt = (
            f"下面是你刚才写的第 {n} 章，但字数不够 {min_chars}（当前 {cn_count}）。\n"
            f"请把它扩写到 {min_chars}-{max_chars} 字，**保持风格和结尾守则**，"
            f"不要增加总结升华。直接输出完整的章节正文。\n\n---\n\n{text}"
        )
        text = client.chat(continue_prompt, max_tokens=model_cfg["max_tokens"])
        cn_count = count_chinese_chars(text)
        print(f"[write] 扩写后 {cn_count} 中文字符")

    # 结尾检测
    issues = check_ending(text)
    if issues:
        print(f"[write] 检出结尾问题 {len(issues)} 处:")
        print(format_issues(issues))

        if has_hard_issues(issues):
            print("[write] 触发自动重写结尾...")
            rewrite_tmpl = load_prompt("rewrite_ending")
            rewrite_prompt = fill_template(rewrite_tmpl, {
                "REASON": format_issues(issues),
                "ENDING_TYPE": chapter.get("ending_type", "场景定格"),
                "ENDING_HINT": chapter.get("ending_hint", ""),
                "ORIGINAL_TEXT": text,
            })
            text = client.chat(rewrite_prompt, max_tokens=model_cfg["max_tokens"])
            cn_count = count_chinese_chars(text)

            # 重写后再检一次（只警告不再重写，避免死循环）
            issues2 = check_ending(text)
            if has_hard_issues(issues2):
                print(f"[write] 警告：重写后仍有问题，人工核查吧\n{format_issues(issues2)}")
            else:
                print("[write] 重写后结尾通过")
    else:
        print("[write] 结尾检测通过")

    # 落盘
    out_dir = ROOT / config["paths"]["output_dir"]
    out_dir.mkdir(exist_ok=True)
    chapter_file = out_dir / f"chapter_{n:02d}.md" if isinstance(n, int) else out_dir / f"chapter_{n}.md"
    chapter_file.write_text(text, encoding="utf-8")
    print(f"[write] 已保存: {chapter_file}  ({cn_count} 中文字)")

    return text


def write_all(client: LLMClient, config: Dict[str, Any], only_chapter: Optional[int] = None) -> None:
    outline = load_cache("outline.json")
    if outline is None:
        raise RuntimeError("未找到 cache/outline.json。请先运行 plan 命令。")

    chapters = outline.get("chapters", [])
    if not chapters:
        raise RuntimeError("大纲里没有章节。")

    previous: List[str] = []
    for ch in chapters:
        n = ch.get("n")
        if only_chapter is not None and n != only_chapter:
            continue
        text = write_chapter(ch, outline, previous, client, config)
        previous.append(text)

    # 合并全书
    if only_chapter is None:
        out_dir = ROOT / config["paths"]["output_dir"]
        full = Path(out_dir / "full_novel.md")
        title = outline.get("title", "新作")
        pitch = outline.get("one_line_pitch", "")
        combined = f"# {title}\n\n> {pitch}\n\n" + "\n\n---\n\n".join(previous)
        full.write_text(combined, encoding="utf-8")
        print(f"\n[write] 全书合并: {full}")
