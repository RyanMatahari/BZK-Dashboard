"""Local JSONL exports and append-only content-addressed evidence snapshots."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def atomic_write(path: Path, content: bytes) -> None:
    """Replace one generated file atomically; annotation files use create-only writes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".bzk-")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_jsonl(path: Path, rows: Iterable[BaseModel | dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for row in rows:
        item = row.model_dump(mode="json") if isinstance(row, BaseModel) else row
        lines.append(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
    atomic_write(path, "".join(lines).encode("utf-8"))


def read_jsonl(path: Path, model: type[T]) -> list[T]:
    with path.open(encoding="utf-8") as handle:
        return [model.model_validate_json(line) for line in handle if line.strip()]


def immutable_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(content)
    except FileExistsError:
        if path.read_bytes() != content:
            raise ValueError(f"immutable snapshot conflict: {path.name}")
