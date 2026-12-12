#!/bin/sh
# schemas/ の JSON Schema から Pydantic モデル（src/dopa_pipeline/models/）を生成する。スキーマを変えたら実行する。
set -eu
cd "$(dirname "$0")/.."
uv run datamodel-codegen \
  --input ../schemas --input-file-type jsonschema \
  --output src/dopa_pipeline/models \
  --output-model-type pydantic_v2.BaseModel --target-python-version 3.13 \
  --use-annotated --field-constraints --use-double-quotes --disable-timestamp \
  --use-schema-description --use-field-description --enum-field-as-literal all \
  --formatters builtin
uv run ruff check --fix --quiet src/dopa_pipeline/models
uv run ruff format --quiet src/dopa_pipeline/models
