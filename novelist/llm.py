"""LLM 抽象层：OpenAI 兼容协议，支持 deepseek / kimi / mock。

所有模型调用都带 task 名（prompt 模板名），mock provider 据此返回
固定的假数据，从而无需 API key 即可端到端调试整条管线。
"""

from __future__ import annotations

import json
import re
import time

from .config import ModelSpec
from . import mock


class LLMError(RuntimeError):
    pass


_LAST_CALL: dict[str, float] = {}


def _throttle(spec: ModelSpec) -> None:
    """按配置的最小调用间隔限流（应对如 10 请求/分钟 的代理端点）。"""
    if spec.min_interval <= 0:
        return
    key = f"{spec.provider}/{spec.model}"
    last = _LAST_CALL.get(key)
    if last is not None:
        wait = spec.min_interval - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
    _LAST_CALL[key] = time.time()


def parse_json_block(text: str):
    """从模型输出中稳健地提取 JSON（容忍 ```json 围栏和前后废话）。"""
    text = text.strip()
    text = re.sub(r"^```(?:json|yaml)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 找第一个 { 或 [ 到最后一个对称括号
    start = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise LLMError(f"模型输出中没有 JSON：{text[:200]}")
    end = max(text.rfind("}"), text.rfind("]"))
    if end <= start:
        raise LLMError(f"模型输出中 JSON 不完整：{text[:200]}")
    return json.loads(text[start : end + 1])


class LLM:
    """单一角色的模型客户端。重试一次，失败抛出 LLMError。"""

    def __init__(self, spec: ModelSpec):
        self.spec = spec

    def complete(
        self,
        task: str,
        system: str,
        user: str,
        *,
        json_mode: bool = False,
        max_tokens: int = 4000,
        temperature: float = 0.7,
        hints: dict | None = None,
    ) -> str:
        if self.spec.provider == "mock":
            return mock.generate(task, hints or {})
        if not self.spec.api_key:
            raise LLMError(
                f"provider {self.spec.provider} 缺少 API key，"
                f"请设置环境变量（如 DEEPSEEK_API_KEY / KIMI_API_KEY）"
            )
        # 推理模型的思考链也占 max_tokens（实测单次推理可耗 7k+），统一给足上限
        # （只是天花板，按实际用量计费）
        max_tokens = max(max_tokens, 32768)
        _throttle(self.spec)
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                return self._call_openai_compat(
                    system, user,
                    json_mode=json_mode, max_tokens=max_tokens, temperature=temperature,
                )
            except Exception as e:  # noqa: BLE001 - 限流/空响应等统一重试
                last_err = e
                if attempt < 2:
                    time.sleep(2 + attempt * 3)
        raise LLMError(f"模型调用失败（task={task}）：{last_err}")

    def _call_openai_compat(
        self, system: str, user: str, *, json_mode: bool, max_tokens: int, temperature: float
    ) -> str:
        try:
            from openai import OpenAI
        except ImportError as e:
            raise LLMError("缺少 openai 依赖：pip install openai（或使用 mock 模式调试）") from e
        client = OpenAI(api_key=self.spec.api_key, base_url=self.spec.base_url)
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = client.chat.completions.create(
                model=self.spec.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
        except Exception:
            if not json_mode:
                raise
            # 部分模型不支持 response_format，降级为纯 prompt 约束
            resp = client.chat.completions.create(
                model=self.spec.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user + "\n\n只输出 JSON，不要输出任何其他文字。"},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        choice = resp.choices[0]
        content = choice.message.content
        if not content:
            raise LLMError(f"模型返回空内容（finish_reason={choice.finish_reason}）")
        return content
