"""结尾检测器。

识别 AI 写作在章节结尾的通病：总结句、解释句、抒情升华。
触发时返回详细的拒绝理由，供重写 prompt 使用。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

# 总结性开头（多出现在段首）
SUMMARY_HEAD_PATTERNS = [
    r"^就这样[，,。]",
    r"^从此[，,。]",
    r"^从此以后",
    r"^从那[天日]起",
    r"^从那以后",
    r"^这[就便]是",
    r"^原来[，,]",
    r"^这一切",
    r"^多年[以后之后过去]",
    r"^若干年[后以后]",
    r"^时间[过得如白]",
    r"^我[终于]?明白[了，,]",
    r"^我忽然明白",
    r"^我知道[，,]",
    r"^我的[新人生新生活新旅程故事]",
    r"^而我[，,]",
    r"^而他[，,]",
]

# 抒情升华词
LYRICAL_WORDS = [
    "多么", "何其", "是啊", "啊，", "呵，",
    "命运的安排", "人生的意义", "永远永远",
    "星辰大海", "披荆斩棘", "乘风破浪",
]

# 向读者解释类（元叙述）
META_EXPLAIN = [
    "这就是我的故事", "这便是", "故事的结局", "故事到这里",
    "回想这一切", "回首往事",
]


@dataclass
class EndingIssue:
    severity: str  # "hard" | "soft"
    reason: str
    snippet: str


def _last_paragraphs(text: str, n: int = 5) -> List[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return paras[-n:] if paras else []


def check_ending(text: str) -> List[EndingIssue]:
    """检查结尾是否有总结/解释/抒情问题。返回问题列表，空列表表示合格。"""
    issues: List[EndingIssue] = []
    tail_paras = _last_paragraphs(text, n=5)
    if not tail_paras:
        return issues

    tail_text = "\n".join(tail_paras)

    # 1. 检测总结性开头
    for para in tail_paras:
        # 剥离引号、括号等
        plain = para.lstrip("【「『\"'（(")
        for pat in SUMMARY_HEAD_PATTERNS:
            if re.match(pat, plain):
                issues.append(EndingIssue(
                    severity="hard",
                    reason=f"出现总结性开头：「{plain[:20]}...」",
                    snippet=para[:60],
                ))
                break

    # 2. 检测抒情升华
    lyrical_hits = [w for w in LYRICAL_WORDS if w in tail_text]
    if len(lyrical_hits) >= 2:
        issues.append(EndingIssue(
            severity="hard",
            reason=f"结尾抒情升华密集：{lyrical_hits}",
            snippet=tail_text[-80:],
        ))
    elif len(lyrical_hits) == 1:
        issues.append(EndingIssue(
            severity="soft",
            reason=f"结尾出现抒情词：{lyrical_hits[0]}",
            snippet=tail_text[-80:],
        ))

    # 3. 检测元叙述解释
    for phrase in META_EXPLAIN:
        if phrase in tail_text:
            issues.append(EndingIssue(
                severity="hard",
                reason=f"向读者解释剧情：出现「{phrase}」",
                snippet=tail_text[-80:],
            ))
            break

    # 4. 感叹号密度（抒情升华的副作用）
    last_para = tail_paras[-1]
    exclaim_count = last_para.count("！") + last_para.count("!")
    if exclaim_count >= 3:
        issues.append(EndingIssue(
            severity="soft",
            reason=f"最后一段感叹号过多（{exclaim_count} 个），疑似抒情",
            snippet=last_para[:80],
        ))

    # 5. 最后一段过长（结尾应短促有力）
    if len(last_para) > 150:
        issues.append(EndingIssue(
            severity="soft",
            reason=f"最后一段过长（{len(last_para)} 字），结尾应短促",
            snippet=last_para[:60] + "...",
        ))

    return issues


def format_issues(issues: List[EndingIssue]) -> str:
    """把问题列表格式化成可塞进 rewrite prompt 的字符串。"""
    if not issues:
        return "无问题"
    lines = []
    for i, issue in enumerate(issues, 1):
        lines.append(f"{i}. [{issue.severity}] {issue.reason}")
        lines.append(f"   片段: {issue.snippet}")
    return "\n".join(lines)


def has_hard_issues(issues: List[EndingIssue]) -> bool:
    return any(i.severity == "hard" for i in issues)
