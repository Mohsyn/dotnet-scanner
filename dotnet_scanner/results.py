"""Persist the most recent drive scan so it can be loaded again.

Stored under %LOCALAPPDATA%\\DotnetScanner\\last-scan.json (override
with DOTNET_SCANNER_RESULTS_PATH for tests/portable use). The snapshot is
intentionally plain JSON so the UI can rebuild DotNetApp objects without
re-scanning the drives.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .config import config_dir


def default_results_path() -> str:
    override = os.environ.get("DOTNET_SCANNER_RESULTS_PATH")
    if override:
        return override
    return os.path.join(config_dir(), "last-scan.json")


def save_results(apps, roots, scan_state="complete", path=None, folders_scanned=0) -> str:
    path = path or default_results_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    payload = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "scan_state": scan_state,
        "roots": list(roots or []),
        "folders_scanned": int(folders_scanned or 0),
        "apps": list(apps or []),
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def load_results(path=None):
    path = path or default_results_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    apps = data.get("apps")
    if not isinstance(apps, list):
        apps = []
    return {
        "scanned_at": str(data.get("scanned_at") or ""),
        "scan_state": str(data.get("scan_state") or "complete"),
        "roots": [str(root) for root in (data.get("roots") or [])],
        "folders_scanned": int(data.get("folders_scanned") or 0),
        "apps": [app for app in apps if isinstance(app, dict)],
    }
