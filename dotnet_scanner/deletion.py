r"""Safe deletion of unused runtime/SDK version folders.

Safety rules enforced here, independent of the UI:
- Only a version folder directly under a dotnet\shared\<framework>\ or
  dotnet\sdk\ directory may be deleted. Anything else is refused.
- The folder name must equal the version being deleted and, for
  runtimes, the parent folder must equal the framework name.
- The dotnet root itself, drive roots and arbitrary user folders can
  therefore never be passed to the recursive delete by mistake.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone


def validate_delete_path(path, kind, framework=None, version=None):
    """Return (ok, reason). kind is "runtime" or "sdk"."""
    if not path:
        return False, "No folder path is known for this version."
    normalised = os.path.normpath(os.path.abspath(path))
    parts = [p.lower() for p in normalised.split(os.sep) if p]
    if kind == "runtime":
        if len(parts) < 4:
            return False, "Path is too short to be a runtime version folder: " + normalised
        if parts[-3] != "shared":
            return False, "Runtime folder must be directly under dotnet\\shared: " + normalised
        if parts[-4] != "dotnet":
            return False, "Runtime folder must belong to a dotnet install root: " + normalised
        if framework and parts[-2] != framework.strip().lower():
            return False, "Framework folder does not match the selected runtime."
        if version and parts[-1] != version.strip().lower():
            return False, "Folder name does not match the selected version."
    elif kind == "sdk":
        if len(parts) < 3:
            return False, "Path is too short to be an SDK version folder: " + normalised
        if parts[-2] != "sdk":
            return False, "SDK folder must be directly under dotnet\\sdk: " + normalised
        if parts[-3] != "dotnet":
            return False, "SDK folder must belong to a dotnet install root: " + normalised
        if version and parts[-1] != version.strip().lower():
            return False, "Folder name does not match the selected version."
    else:
        return False, "Unknown version kind: " + str(kind)
    if not os.path.isdir(normalised):
        return False, "Folder no longer exists: " + normalised
    return True, ""


def folder_size(path) -> int:
    total = 0
    for dirpath, _dirnames, filenames in os.walk(path, onerror=lambda _e: None):
        for filename in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, filename))
            except OSError:
                continue
    return total


def delete_version(path, kind, framework=None, version=None):
    """Delete one validated version folder. Returns (ok, message)."""
    ok, reason = validate_delete_path(path, kind, framework, version)
    if not ok:
        return False, reason
    try:
        shutil.rmtree(path)
    except PermissionError:
        return False, (
            "Permission denied while deleting " + path +
            ". Re-run the app as Administrator to delete versions under Program Files."
        )
    except OSError as exc:
        return False, "Could not delete " + path + " (" + str(exc) + ")"
    if os.path.exists(path):
        return False, "Folder still exists after deletion attempt: " + path
    return True, "Deleted " + path


# ---------------------------------------------------------------------------
# Safe delete: move version folders into a user-chosen staging folder and
# append a record to <staging>\dotnet-scanner-manifest.json so nothing is
# lost and the user can delete (or move back) later themselves.
# ---------------------------------------------------------------------------

MANIFEST_NAME = "dotnet-scanner-manifest.json"


def manifest_path(staging_root) -> str:
    return os.path.join(staging_root, MANIFEST_NAME)


def append_manifest(staging_root, entry):
    """Append one entry to the staging manifest JSON list. Returns its path."""
    os.makedirs(staging_root, exist_ok=True)
    path = manifest_path(staging_root)
    entries = []
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                entries = data
            elif isinstance(data, dict) and isinstance(data.get("entries"), list):
                entries = data["entries"]
        except (OSError, ValueError):
            backup = path + ".corrupt-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + ".bak"
            try:
                os.replace(path, backup)
            except OSError:
                pass
            entries = []
    entries.append(entry)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(entries, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def staging_target(staging_root, kind, framework, version):
    if kind == "runtime":
        return os.path.join(staging_root, framework or "unknown-framework", version)
    return os.path.join(staging_root, "sdk", version)


def move_version(path, kind, framework, version, staging_root):
    """Move one validated version folder into the staging folder.

    Returns (ok, message, entry_or_None). Never overwrites: if the target
    already exists a timestamp suffix is added.
    """
    ok, reason = validate_delete_path(path, kind, framework, version)
    if not ok:
        return False, reason, None
    if not staging_root:
        return False, "No staging folder was selected.", None
    try:
        size = folder_size(path)
    except Exception:
        size = 0
    target = staging_target(staging_root, kind, framework, version)
    if os.path.exists(target):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        target = target + "-" + stamp
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.move(path, target)
    except PermissionError:
        return False, (
            "Permission denied while moving " + path +
            ". Re-run the app as Administrator to move versions under Program Files."
        ), None
    except OSError as exc:
        return False, "Could not move " + path + " (" + str(exc) + ")", None
    if os.path.isdir(path):
        # shutil.move across drives copies then deletes the source; remove
        # any leftover so the version folder only exists in staging.
        try:
            shutil.rmtree(path)
        except OSError:
            pass
    entry = {
        "moved_at": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "framework": framework or "",
        "version": version or "",
        "original_path": os.path.abspath(path),
        "staged_path": os.path.abspath(target),
        "size_bytes": size,
    }
    try:
        append_manifest(staging_root, entry)
    except OSError as exc:
        return False, (
            "Moved to " + target + " but could not update the manifest (" + str(exc) + "). "
            "The folder was moved; please note its new location."
        ), entry
    return True, "Moved " + os.path.abspath(path) + " -> " + os.path.abspath(target), entry

