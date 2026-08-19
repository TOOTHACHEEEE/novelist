"""prompt 模板加载：项目目录可覆盖包内默认模板。

模板文件格式（Markdown）：
    ## system
    系统提示词，支持 $变量 占位
    ## user
    用户提示词，支持 $变量 占位

prompt 是本项目的一等资产：版本化管理、可 diff、可按项目覆盖。
"""

from __future__ import annotations

import string
from pathlib import Path

_PACKAGE_PROMPTS = Path(__file__).parent / "prompts"


def _load_template(project_root: Path | None, name: str) -> str:
    candidates = []
    if project_root is not None:
        candidates.append(Path(project_root) / "prompts" / f"{name}.md")
    candidates.append(_PACKAGE_PROMPTS / f"{name}.md")
    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8")
    raise FileNotFoundError(f"找不到 prompt 模板：{name}.md（搜索过：{candidates}）")


def render(project_root: Path | None, name: str, **variables: str) -> tuple[str, str]:
    """渲染模板，返回 (system, user)。"""
    text = _load_template(project_root, name)
    system_part, user_part = _split_sections(text, name)
    tpl_vars = {k: ("" if v is None else str(v)) for k, v in variables.items()}
    return (
        string.Template(system_part).substitute(tpl_vars).strip(),
        string.Template(user_part).substitute(tpl_vars).strip(),
    )


def _split_sections(text: str, name: str) -> tuple[str, str]:
    system_lines: list[str] = []
    user_lines: list[str] = []
    current: list[str] | None = None
    for line in text.splitlines():
        head = line.strip().lower()
        if head == "## system":
            current = system_lines
            continue
        if head == "## user":
            current = user_lines
            continue
        if current is not None:
            current.append(line)
    if not system_lines:
        raise ValueError(f"模板 {name}.md 缺少 '## system' 段")
    return "\n".join(system_lines), "\n".join(user_lines)
