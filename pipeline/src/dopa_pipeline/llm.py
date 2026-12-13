"""OpenAI 互換 API で LLM を呼ぶ。クラウドでは vLLM、ローカルでは Ollama / LM Studio。

DOPA_LLM_BASE_URL  既定は Ollama の http://localhost:11434/v1
DOPA_LLM_MODEL     既定は gemma4:26b-a4b
DOPA_LLM_BACKEND   ollama / vllm（thinking を無効にする方法が違う）
"""

import json
import os
import sys
import time
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

MAX_ATTEMPTS = 3


class LlmOutputError(Exception):
    """何度試しても、スキーマに合う出力が得られなかった。"""


class Llm:
    def __init__(
        self,
        base_url: str,
        model: str,
        backend: str,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        frequency_penalty: float = 0.3,
    ):
        self.client = OpenAI(base_url=base_url, api_key=os.environ.get("DOPA_LLM_API_KEY", "unused"), timeout=600)
        self.model = model
        self.backend = backend
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.frequency_penalty = frequency_penalty

    @classmethod
    def from_env(cls) -> "Llm":
        return cls(
            base_url=os.environ.get("DOPA_LLM_BASE_URL", "http://localhost:11434/v1"),
            model=os.environ.get("DOPA_LLM_MODEL", "gemma4:26b-a4b"),
            backend=os.environ.get("DOPA_LLM_BACKEND", "ollama"),
            max_tokens=int(os.environ.get("DOPA_LLM_MAX_TOKENS", "4096")),
            frequency_penalty=float(os.environ.get("DOPA_LLM_FREQUENCY_PENALTY", "0.3")),
        )

    def _extra_body(self) -> dict:
        # thinking は出力が数倍に増えるだけなので無効にする。
        # Ollama の OpenAI 互換 API は {"think": False} を無視する（推論が message.reasoning に出続け、
        # 出力の上限まで使い切ることもある）。reasoning_effort: "none" なら止まる
        if self.backend == "vllm":
            return {"chat_template_kwargs": {"enable_thinking": False}}
        return {"reasoning_effort": "none"}

    def structured(self, system: str, user: str, output: type[T], validate=None) -> T:
        """output のスキーマに沿った JSON を出させて検証する。validate は追加の検証（失敗時は ValueError）。"""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        last_error: Exception | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            started = time.monotonic()
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                frequency_penalty=self.frequency_penalty,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": output.__name__, "schema": output.model_json_schema(), "strict": True},
                },
                extra_body=self._extra_body(),
            )
            choice = response.choices[0]
            content = choice.message.content or ""
            tokens = response.usage.completion_tokens if response.usage else None
            elapsed = time.monotonic() - started
            try:
                if choice.finish_reason == "length":
                    raise ValueError(f"出力の上限（{self.max_tokens} トークン）で打ち切られた")
                parsed = output.model_validate(json.loads(content))
                if validate is not None:
                    validate(parsed)
                _log(f"{output.__name__} ok (attempt {attempt}, {tokens} tokens, {elapsed:.0f}s)")
                return parsed
            except (json.JSONDecodeError, ValidationError, ValueError) as e:
                last_error = e
                _log(f"{output.__name__} retry (attempt {attempt}, {tokens} tokens, {elapsed:.0f}s): {str(e)[:120]}")
                if choice.finish_reason == "length":
                    # 暴走したのか、普通に長いだけなのかを後で見分けられるように末尾を残す
                    _log(f"  truncated tail: {content[-160:]!r}")
        raise LlmOutputError(f"{output.__name__} の出力が {MAX_ATTEMPTS} 回とも不正: {last_error}")


def _log(message: str) -> None:
    """作り直しの回数・理由・時間を後で集計できるように、1 回の呼び出しごとに 1 行出す。"""
    print(f"[llm] {message}", file=sys.stderr, flush=True)
