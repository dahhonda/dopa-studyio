"""PDF・図・音声などのファイルの置き場所。ローカルではディレクトリ、本番では S3 を使う。

キーのレイアウトは docs/design.md の「S3 レイアウト」に従う。

    DOPA_STORAGE=local:../data/storage   # ローカル開発
    DOPA_STORAGE=s3://<bucket>          # 本番
"""

import os
from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError(f"不正なキー: {key}")
        return path

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3Storage:
    def __init__(self, bucket: str):
        import botocore.session

        self.bucket = bucket
        self.client = botocore.session.get_session().create_client("s3")

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()


def from_env() -> Storage:
    spec = os.environ.get("DOPA_STORAGE", "local:../data/storage")
    if spec.startswith("s3://"):
        return S3Storage(spec.removeprefix("s3://").strip("/"))
    if spec.startswith("local:"):
        return LocalStorage(Path(spec.removeprefix("local:")))
    raise ValueError(f"DOPA_STORAGE の形式が不正: {spec}")


def material_key(material_id: str, name: str) -> str:
    return f"materials/{material_id}/{name}"


CONTENT_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "wav": "audio/wav",
}


def content_type(ext: str) -> str:
    return CONTENT_TYPES.get(ext.lower(), "application/octet-stream")
