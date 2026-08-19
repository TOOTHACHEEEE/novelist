"""上下文工程：为写某一章组装"上下文包"。

模型永远只看到写好这一章所需的东西：本章纲、出场人物的当前状态、
到期的伏笔任务、进行中的伏笔清单、滚动摘要、上一章结尾。
这既绕开上下文窗口限制，也压低模型自由发挥跑偏的概率。
"""

from __future__ import annotations

from pathlib import Path

import yaml

from . import bible


def characters_brief(root: Path, names: list[str] | None = None) -> str:
    """出场人物的档案精简版（profile 要点 + 当前状态）。"""
    data = bible.load_characters(root)
    chars = data.get("characters", [])
    if names:
        picked = [c for c in chars if c.get("name") in names]
        missing = [n for n in names if not any(c.get("name") == n for c in picked)]
        if missing:
            # 名单里有档案外的人物，把剩余档案也附上，避免漏人
            picked = chars
    else:
        picked = chars
    lines = []
    for c in picked:
        p = c.get("personality") or {}
        st = c.get("state") or {}
        samples = "；".join(c.get("speech_samples") or [])
        lines.append(
            f"### {c.get('name')}（{c.get('role')}）\n"
            f"- 身份：{c.get('identity')}\n"
            f"- 性格：表层 {p.get('surface')}；内里 {p.get('inner')}；矛盾点 {p.get('contradiction')}\n"
            f"- 说话方式：{c.get('speech_style')}；示例：{samples}\n"
            f"- 当前状态：位于 {st.get('location')}，身体 {st.get('condition')}，心境 {st.get('mood')}\n"
            f"- 知道的事：{'；'.join(st.get('knows') or [])}\n"
            f"- 持有物：{'；'.join(st.get('items') or [])}\n"
            f"- 人际关系：{yaml.safe_dump(st.get('relationships') or {}, allow_unicode=True, default_flow_style=True).strip()}"
        )
    return "\n\n".join(lines) if lines else "（暂无人物档案）"


def foreshadowing_brief(root: Path, chapter: int) -> str:
    """本章伏笔任务 + 进行中伏笔清单。"""
    due = bible.ledger_due(bible.load_ledger(root), chapter)
    lines = []
    if due["to_plant"]:
        lines.append("本章需要【埋设】的伏笔：")
        for i in due["to_plant"]:
            lines.append(f"- [{i['id']}] {i.get('desc')}（写法提示：{i.get('note') or '自然融入，不解释'}）")
    if due["to_payoff"]:
        lines.append("本章需要【回收】的伏笔：")
        for i in due["to_payoff"]:
            lines.append(f"- [{i['id']}] {i.get('desc')}（{i.get('note') or ''}）")
    if due["active"]:
        lines.append("进行中（已埋未收）的伏笔，不要提前解释或遗忘：")
        for i in due["active"]:
            lines.append(f"- [{i['id']}] {i.get('desc')}（第{(i.get('payoff') or {}).get('chapter', '?')}章回收）")
    return "\n".join(lines) if lines else "本章无伏笔任务。"


def build_draft_context(root: Path, chapter_entry: dict, beats_text: str, volume: int = 1) -> str:
    """组装写正文的完整上下文包（Markdown）。"""
    n = chapter_entry["number"]
    sections = [
        f"## 本章信息\n章节号：第{n}章\n标题：{chapter_entry.get('title')}\n"
        f"梗概：{chapter_entry.get('synopsis')}\n"
        f"视角人物：{chapter_entry.get('pov')}\n"
        f"情绪/风格标签：{'、'.join(chapter_entry.get('emotion_tags') or [])}",
        f"## 本章场景纲（beats）\n{beats_text}",
        f"## 出场人物档案\n{characters_brief(root, chapter_entry.get('characters'))}",
        f"## 伏笔任务\n{foreshadowing_brief(root, n)}",
    ]
    summaries = bible.read_summaries(root, n, volume)
    if summaries:
        sections.append("## 前情摘要\n" + "\n".join(summaries))
    tail = bible.prev_chapter_tail(root, n, volume)
    if tail:
        sections.append(f"## 上一章结尾（保持衔接，不要复述）\n……{tail}")
    return "\n\n".join(sections)
