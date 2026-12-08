r"""Persistent store for items ignored from future searches.

Stored as a small JSON file under %LOCALAPPDATA%\DotnetScanner
(override with DOTNET_SCANNER_IGNORED_PATH for tests/portable use).
The file is a JSON list of IgnoredItem dicts, rewritten atomically.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .models import IgnoredItem


def default_ignored_path() -> str:
    override = os.environ.get("DOTNET_SCANNER_IGNORED_PATH")
    if override:
        return override
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(local, "DotnetScanner", "ignored-items.json")


def load_ignored(path=None):
    path = path or default_ignored_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("items") or []
    items = []
    if isinstance(data, list):
        for entry in data:
            if isinstance(entry, dict) and entry.get("kind") and entry.get("key"):
                items.append(IgnoredItem.from_dict(entry))
    return items


def save_ignored(items, path=None):
    path = path or default_ignored_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump([item.to_dict() for item in items], handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)


def add_ignored(item: IgnoredItem, path=None):
    items = load_ignored(path)
    for existing in items:
        if existing.kind == item.kind and existing.key == item.key:
            return items, False
    if not item.ignored_at:
        item.ignored_at = datetime.now(timezone.utc).isoformat()
    items.append(item)
    save_ignored(items, path)
    return items, True


def remove_ignored(kind, key, path=None):
    items = load_ignored(path)
    kept = [i for i in items if not (i.kind == kind and i.key == key)]
    if len(kept) != len(items):
        save_ignored(kept, path)
    return kept


def ignored_keys(items, kind):
    return {i.key for i in items if i.kind == kind}


def ignored_app_folders(items):
    """App folders and user-added folders that must be pruned during scans."""
    return {
        os.path.normpath(i.key).lower()
        for i in items
        if i.kind in ("app", "folder") and i.key
    }

