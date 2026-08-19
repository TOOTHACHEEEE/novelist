"""项目配置：加载 project.yaml，解析模型分工。

模型按"角色"配置：planner（规划/大纲）、writer（正文）、auditor（审计）。
某个角色的 provider 没有 API key 时，自动回落到任何可用的 provider，
保证只有一把 key 也能跑通全流程。

用户级配置（不进仓库）：~/.config/novelist/config.yaml
    providers:
      deepseek:
        base_url: https://models.sjtu.edu.cn/api/v1   # 代理/自定义端点
        api_key: sk-...                                # 优先于环境变量
        model: deepseek-chat                           # 该端点下的调用名
        min_interval_seconds: 6                        # 限流（如 10 请求/分钟）
优先级：project.yaml 显式值 > 用户配置文件 > 环境变量 > 内置默认。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEFAULT_BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "kimi": "https://api.moonshot.cn/v1",
}

# provider -> 环境变量（按优先级）
KEY_ENVS = {
    "deepseek": ["DEEPSEEK_API_KEY"],
    "kimi": ["KIMI_API_KEY", "MOONSHOT_API_KEY"],
}

DEFAULT_MODELS = {
    "deepseek": "deepseek-v4-flash",
    "kimi": "kimi-k3",
}

ROLES = ("planner", "writer", "auditor")

USER_CONFIG_PATH = Path.home() / ".config" / "novelist" / "config.yaml"


@dataclass
class ModelSpec:
    provider: str
    model: str
    base_url: str | None = None
    api_key: str | None = None
    min_interval: float = 0.0  # 两次调用之间的最小间隔（秒），用于限流


@dataclass
class ProjectConfig:
    root: Path
    title: str = "未命名"
    genre: str = ""
    seed: str = ""
    target_chapters: int = 6
    chapter_words: int = 2500
    models: dict[str, ModelSpec] = field(default_factory=dict)


def _user_providers() -> dict:
    if not USER_CONFIG_PATH.exists():
        return {}
    try:
        raw = yaml.safe_load(USER_CONFIG_PATH.read_text(encoding="utf-8")) or {}
        return raw.get("providers") or {}
    except Exception:
        return {}


def find_api_key(provider: str) -> str | None:
    user = _user_providers().get(provider) or {}
    if user.get("api_key"):
        return user["api_key"]
    for env in KEY_ENVS.get(provider, []):
        key = os.environ.get(env)
        if key:
            return key
    return None


def _available_provider() -> str | None:
    if os.environ.get("NOVELIST_PROVIDER") == "mock":
        return "mock"
    for provider in KEY_ENVS:
        if find_api_key(provider):
            return provider
    return None


def _resolve_role(raw: dict | None, role: str) -> ModelSpec:
    # NOVELIST_PROVIDER=mock 是绝对开关：所有角色强制走 mock，无视 key 与配置
    if os.environ.get("NOVELIST_PROVIDER") == "mock":
        return ModelSpec(provider="mock", model="mock")
    raw = raw or {}
    provider = raw.get("provider") or _available_provider() or "mock"
    if provider == "mock":
        return ModelSpec(provider="mock", model="mock")
    user = _user_providers().get(provider) or {}
    spec = ModelSpec(
        provider=provider,
        model=raw.get("model") or user.get("model") or DEFAULT_MODELS.get(provider, ""),
        base_url=raw.get("base_url")
        or user.get("base_url")
        or os.environ.get(f"NOVELIST_{provider.upper()}_BASE_URL")
        or DEFAULT_BASE_URLS.get(provider),
        api_key=find_api_key(provider),
        min_interval=float(user.get("min_interval_seconds") or 0),
    )
    if not spec.api_key:
        # 该 provider 没 key，回落到任何可用的
        fallback = _available_provider()
        if fallback and fallback != provider:
            return _resolve_role({"provider": fallback}, role)
    return spec


def load_project(root: str | Path) -> ProjectConfig:
    root = Path(root).resolve()
    path = root / "project.yaml"
    if not path.exists():
        raise FileNotFoundError(f"不是 novelist 项目目录（缺少 project.yaml）：{root}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = ProjectConfig(
        root=root,
        title=str(raw.get("title", "未命名")),
        genre=raw.get("genre", "") or "",
        seed=str(raw.get("seed", "") or "").strip(),
        target_chapters=int(raw.get("target_chapters", 6)),
        chapter_words=int(raw.get("chapter_words", 2500)),
    )
    models_raw = raw.get("models") or {}
    for role in ROLES:
        cfg.models[role] = _resolve_role(models_raw.get(role), role)
    return cfg


PROJECT_YAML_TEMPLATE = """\
# novelist 项目配置
title: {title}
genre: ""            # 题材标签，如：无限流/悬疑/都市
seed: |              # 你给的题材种子（一句话脑洞），可随时改
  {seed}

# 篇幅规划（v0 先跑短篇/单卷）
target_chapters: 6   # 本章数
chapter_words: 2500  # 每章目标字数

# 模型分工：按角色配 provider，model/base_url 省略时走
# 用户级配置（~/.config/novelist/config.yaml）或内置默认。
# provider 可选：deepseek / kimi / mock（mock 不消耗 API，用于调试管线）
# API key 从环境变量或用户级配置读：DEEPSEEK_API_KEY / KIMI_API_KEY
models:
  planner: {{provider: kimi}}        # 规划/大纲/批判：推理强的
  writer:  {{provider: deepseek}}    # 正文：文笔好的、便宜的
  auditor: {{provider: kimi}}        # 审计：刻意与 writer 不同
"""
