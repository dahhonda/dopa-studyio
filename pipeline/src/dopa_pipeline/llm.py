"""OpenAI 互換 API で LLM を呼ぶ。クラウドでは vLLM、ローカルでは Ollama / LM Studio。

DOPA_LLM_BASE_URL  既定は Ollama の http://localhost:11434/v1
DOPA_LLM_MODEL     既定は gemma4:26b-a4b
DOPA_LLM_BACKEND   ollama / vllm（thinking を無効にする方法が違う）
DOPA_LLM_WAIT_SECONDS  LLM のサーバーが応答するまで待つ上限（既定 0 = 待たない）。クラウドでは、同じタスクの
                       vLLM がモデルを読み込み終わるまで待つ
DOPA_LLM_MAX_TOKENS / DOPA_LLM_FREQUENCY_PENALTY  生成の上限トークン数と繰り返しの抑制（既定値は Llm.from_env）
DOPA_LLM_API_KEY   API キー（ローカルの Ollama と vLLM では要らない）
DOPA_LLM_CONCURRENCY  LLM を並列に呼ぶ数（読むのは generate_step.CONCURRENCY）
"""

import json
import os
import sys
import time
from typing import TypeVar

from openai import APIConnectionError, APIStatusError, OpenAI
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

MAX_ATTEMPTS = 3
# 生の空白（改行・スペース）がこれだけ続いたら、空白の暴走とみなしてその場で打ち切る。
# JSON の文字列の中の改行は \n とエスケープされるので、生の空白が続くのは項目の間で暴走したときだけ
WHITESPACE_RUNAWAY = 200


class WhitespaceGuard:
    """ストリーミングで受け取った出力の末尾に、生の空白がどれだけ続いているかを数える。"""

    def __init__(self, limit: int = WHITESPACE_RUNAWAY):
        self.limit = limit
        self.run = 0

    def feed(self, delta: str) -> bool:
        """delta を足したあとに空白の暴走になっていれば True。"""
        stripped = delta.rstrip()
        if stripped:
            self.run = len(delta) - len(stripped)
        else:
            self.run += len(delta)
        return self.run > self.limit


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
        wait_seconds: int = 0,
    ):
        self.client = OpenAI(base_url=base_url, api_key=os.environ.get("DOPA_LLM_API_KEY", "unused"), timeout=600)
        self.model = model
        self.backend = backend
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.frequency_penalty = frequency_penalty
        self.wait_seconds = wait_seconds

    @classmethod
    def from_env(cls) -> "Llm":
        return cls(
            base_url=os.environ.get("DOPA_LLM_BASE_URL", "http://localhost:11434/v1"),
            model=os.environ.get("DOPA_LLM_MODEL", "gemma4:26b-a4b"),
            backend=os.environ.get("DOPA_LLM_BACKEND", "ollama"),
            max_tokens=int(os.environ.get("DOPA_LLM_MAX_TOKENS", "4096")),
            frequency_penalty=float(os.environ.get("DOPA_LLM_FREQUENCY_PENALTY", "0.3")),
            wait_seconds=int(os.environ.get("DOPA_LLM_WAIT_SECONDS", "0")),
        )

    def wait_until_ready(self, interval: float = 10) -> None:
        """LLM のサーバーがモデルの一覧を返すまで待つ。vLLM はモデルを読み込み終えてから応答し始める。"""
        if self.wait_seconds <= 0:
            return
        started = time.monotonic()
        while True:
            try:
                self.client.with_options(timeout=10, max_retries=0).models.list()
                _log(f"server ready ({time.monotonic() - started:.0f}s)")
                return
            except (APIConnectionError, APIStatusError) as e:
                if time.monotonic() - started > self.wait_seconds:
                    raise TimeoutError(f"LLM のサーバーが {self.wait_seconds} 秒たっても応答しない: {e}") from e
                time.sleep(interval)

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
            content, finish_reason, tokens = self._stream(messages, output)
            elapsed = time.monotonic() - started
            try:
                if finish_reason == "whitespace":
                    raise ValueError(f"空白の暴走（生の空白が {WHITESPACE_RUNAWAY} 文字を超えて続いた）")
                if finish_reason == "length":
                    raise ValueError(f"出力の上限（{self.max_tokens} トークン）で打ち切られた")
                parsed = output.model_validate(json.loads(content))
                if validate is not None:
                    validate(parsed)
                _log(f"{output.__name__} ok (attempt {attempt}, {tokens} tokens, {elapsed:.0f}s)")
                return parsed
            except (json.JSONDecodeError, ValidationError, ValueError) as e:
                last_error = e
                _log(f"{output.__name__} retry (attempt {attempt}, {tokens} tokens, {elapsed:.0f}s): {str(e)[:120]}")
                if finish_reason == "length":
                    # 暴走したのか、普通に長いだけなのかを後で見分けられるように末尾を残す
                    _log(f"  truncated tail: {content[-160:]!r}")
        raise LlmOutputError(f"{output.__name__} の出力が {MAX_ATTEMPTS} 回とも不正: {last_error}")

    def _stream(self, messages: list[dict], output: type[BaseModel]) -> tuple[str, str | None, int | None]:
        """出力を少しずつ受け取り、(本文, 終わった理由, 出力トークン数) を返す。

        空白の暴走は、出力の上限まで待たずにその場で打ち切り、終わった理由を "whitespace" にする。
        """
        stream = self.client.chat.completions.create(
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
            stream=True,
            stream_options={"include_usage": True},
        )
        parts: list[str] = []
        finish_reason: str | None = None
        tokens: int | None = None
        guard = WhitespaceGuard()
        with stream:
            for chunk in stream:
                if chunk.usage is not None:
                    tokens = chunk.usage.completion_tokens
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content or ""
                parts.append(delta)
                if guard.feed(delta):
                    finish_reason = "whitespace"
                    break
                finish_reason = chunk.choices[0].finish_reason or finish_reason
        return "".join(parts), finish_reason, tokens


def _log(message: str) -> None:
    """作り直しの回数・理由・時間を後で集計できるように、1 回の呼び出しごとに 1 行出す。"""
    print(f"[llm] {message}", file=sys.stderr, flush=True)
