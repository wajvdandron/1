"""CLI 入口。

用法：
    python -m src.main analyze reference/xxx.txt
    python -m src.main plan --theme "高考志愿被闺蜜改" --twist "金手指换成系统批注"
    python -m src.main write [--only 3]
    python -m src.main run reference/xxx.txt --theme "..." --twist "..."
"""
from __future__ import annotations

import click

from .analyzer import analyze_reference
from .client import LLMClient, ModelConfig
from .planner import plan_outline
from .utils import load_config
from .writer import write_all


def _build_client() -> LLMClient:
    cfg = load_config()
    m = cfg["model"]
    return LLMClient(ModelConfig(
        name=m["name"],
        temperature=m["temperature"],
        max_tokens=m["max_tokens"],
        max_retries=m["max_retries"],
        retry_delay_seconds=m["retry_delay_seconds"],
        target_chars=m["target_chars_per_call"],
        min_chars=m["min_chars_per_call"],
        max_chars=m["max_chars_per_call"],
    ))


@click.group()
def cli():
    """novel-mimic: 网文仿写辅助工具"""


@cli.command()
@click.argument("reference_path", type=click.Path(exists=True))
def analyze(reference_path: str):
    """分析参考小说，提取抽象骨架到 cache/skeleton.json"""
    client = _build_client()
    analyze_reference(reference_path, client)


@cli.command()
@click.option("--theme", required=True, help="新作题材方向")
@click.option("--twist", default="", help="额外创新点（可选）")
def plan(theme: str, twist: str):
    """基于骨架 + 主题，生成新作大纲到 cache/outline.json"""
    client = _build_client()
    plan_outline(theme, twist, client)


@cli.command()
@click.option("--only", type=int, default=None, help="只写指定某一节（n 从 1 开始）")
def write(only: int):
    """按大纲写导语 + 逐节生成，存到 output/"""
    client = _build_client()
    cfg = load_config()
    write_all(client, cfg, only_section=only)


@cli.command()
@click.argument("reference_path", type=click.Path(exists=True))
@click.option("--theme", required=True)
@click.option("--twist", default="")
def run(reference_path: str, theme: str, twist: str):
    """一键全流程：analyze + plan + write"""
    client = _build_client()
    analyze_reference(reference_path, client)
    plan_outline(theme, twist, client)
    write_all(client, load_config())


if __name__ == "__main__":
    cli()
