from __future__ import annotations
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import MANIFEST_PATH


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        print(f"Error: manifest at {path} is corrupt ({e}). Fix or delete it.", file=sys.stderr)
        sys.exit(1)


def save_manifest(manifest: dict, path: Path = MANIFEST_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2))
    tmp.replace(path)


def record_file(manifest: dict, file_path: Path) -> dict:
    stat = file_path.stat()
    manifest[str(file_path.resolve())] = {
        "abs_path": str(file_path.resolve()),
        "last_indexed": datetime.now(timezone.utc).isoformat(),
        "size_bytes": stat.st_size,
    }
    return manifest


def remove_file(manifest: dict, filename: str) -> dict:
    manifest.pop(filename, None)
    return manifest


def get_entry(manifest: dict, filename: str) -> dict | None:
    return manifest.get(filename)


def is_stale(entry: dict, current_path: Path | None = None) -> tuple[bool, str]:
    path = Path(entry["abs_path"]) if current_path is None else current_path
    if not path.exists():
        return True, "file missing"
    stat = path.stat()
    if stat.st_size != entry["size_bytes"]:
        return True, "size changed"
    last_indexed = datetime.fromisoformat(entry["last_indexed"])
    mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    if mtime > last_indexed:
        return True, "modified since last index"
    return False, "up to date"
