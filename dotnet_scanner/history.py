"""Persistent history of folders deleted or moved by Dotnet Scanner.

Stored as a JSON list under %LOCALAPPDATA%\\DotnetScanner\\history.json
(override with DOTNET_SCANNER_HISTORY_PATH for tests/portable use).

Entries look like::

    {
      "id": "…",
      "action": "moved" | "deleted",
      "kind": "runtime" | "sdk",
      "framework": "Microsoft.NETCore.App",
      "version": "8.0.2",
      "name": "Microsoft.NETCore.App 8.0.2",
      "original_path": "C:\\Program Files\\dotnet\\shared\\...",
      "staged_path": "C:\\DotnetScannerStaging\\...",
      "size_bytes": 123,
      "moved_at": "2026-…",
      "status": "moved" | "deleted" | "restored",
      "restored_at": "",
      "note": ""
    }

Only "moved" entries can be restored: the folder still exists in the
staging folder. Permanently deleted entries are kept as a history record.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from uuid import uuid4

from .config import config_dir


def default_history_path() -> str:
    override = os.environ.get("DOTNET_SCANNER_HISTORY_PATH")
    if override:
        return override
    return os.path.join(config_dir(), "history.json")


def load_history(path=None) -> list:
    path = path or default_history_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("entries") or []
    if not isinstance(data, list):
        return []
    return [entry for entry in data if isinstance(entry, dict)]


def save_history(entries, path=None) -> str:
    path = path or default_history_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(list(entries), handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def new_entry(action, kind, framework, version, name, original_path, staged_path="", size_bytes=0, status=None, note=""):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": uuid4().hex,
        "action": action,
        "kind": kind,
        "framework": framework or "",
        "version": version or "",
        "name": name or "",
        "original_path": os.path.abspath(original_path) if original_path else "",
        "staged_path": os.path.abspath(staged_path) if staged_path else "",
        "size_bytes": int(size_bytes or 0),
        "moved_at": now,
        "status": status or action,
        "restored_at": "",
        "note": note or "",
    }


def add_history_entry(entry, path=None) -> list:
    entries = load_history(path)
    entries.append(entry)
    save_history(entries, path)
    return entries


def update_history_entry(entry_id, path=None, **changes) -> list:
    entries = load_history(path)
    for entry in entries:
        if entry.get("id") == entry_id:
            entry.update(changes)
            break
    save_history(entries, path)
    return entries
