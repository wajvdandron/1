"""通用工具：加载配置、读写缓存、读 prompt 模板。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config() -> Dict[str, Any]:
    with open(ROOT / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_prompt(name: str) -> str:
    path = ROOT / "prompts" / f"{name}.md"
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def fill_template(template: str, variables: Dict[str, str]) -> str:
    """{{KEY}} -> value 替换。"""
    out = template
    for key, val in variables.items():
        out = out.replace(f"{{{{{key}}}}}", str(val))
    return out


def save_cache(filename: str, data: Any) -> Path:
    cache_dir = ROOT / "cache"
    cache_dir.mkdir(exist_ok=True)
    path = cache_dir / filename
    if isinstance(data, (dict, list)):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(data))
    return path


def load_cache(filename: str) -> Any:
    path = ROOT / "cache" / filename
    if not path.exists():
        return None
    if filename.endswith(".json"):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def extract_json(text: str) -> Dict[str, Any]:
    """从 LLM 返回中抽 JSON。宽松处理 ```json 包裹和前后废话。"""
    # 去掉 markdown code fence
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # 找第一个 { 到最后一个 }
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start:end + 1])
    raise ValueError(f"无法从响应中提取 JSON:\n{text[:300]}")


def ensure_dirs(*names: str) -> None:
    for name in names:
        (ROOT / name).mkdir(exist_ok=True)
