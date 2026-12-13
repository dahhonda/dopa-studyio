# 解析タスク（Fargate）と生成タスクのワーカー（GPU インスタンス）で使うイメージ。
# どちらも `dopa <コマンド>` を Step Functions から渡して動かす
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# 依存だけを先に入れて、コードの変更でキャッシュが無効にならないようにする
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev

USER nobody
ENTRYPOINT []
CMD ["dopa", "--help"]
