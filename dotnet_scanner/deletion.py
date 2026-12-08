r"""Safe deletion of unused runtime/SDK version folders.

Safety rules enforced here, independent of the UI:
- Only a version folder directly under a dotnet\shared\<framework>\ or
  dotnet\sdk\ directory may be deleted. Anything else is refused.
- The folder name must equal the version being deleted and, for
  runtimes, the parent folder must equal the framework name.
- The dotnet root itself, drive roots and arbitrary user folders can
  therefore never be passed to the recursive delete by mistake.

Moves are transactional: if Windows refuses a move because a file is
locked (or for any other reason), the source folder is left/restored in
its original location and the caller can mark it as unmovable.
"""

from __future__ import annotations

import errno
import json
import os
import shutil
from datetime import datetime, timezone
from uuid import uuid4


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


def _is_cross_device(exc) -> bool:
    return getattr(exc, "winerror", None) == 17 or getattr(exc, "errno", None) == errno.EXDEV


def _restore_tree(source, target):
    """Copy anything missing from source into target (used after a partial delete)."""
    try:
        os.makedirs(target, exist_ok=True)
    except OSError:
        return
    for dirpath, _dirnames, filenames in os.walk(source, onerror=lambda _e: None):
        rel = os.path.relpath(dirpath, source)
        dest_dir = target if rel == "." else os.path.join(target, rel)
        try:
            os.makedirs(dest_dir, exist_ok=True)
        except OSError:
            continue
        for name in filenames:
            src_file = os.path.join(dirpath, name)
            dst_file = os.path.join(dest_dir, name)
            if os.path.exists(dst_file):
                continue
            try:
                shutil.copy2(src_file, dst_file)
            except OSError:
                continue


def _move_with_rollback(source, target):
    """Move source to target; on failure leave source in its original state.

    A same-volume rename is atomic and instantly fails if the folder is
    locked. Across volumes we copy first and only remove the source after
    the copy succeeded; if removing the source fails, the missing files
    are copied back from the target before the target copy is discarded.
    """
    try:
        os.rename(source, target)
        return
    except OSError as exc:
        if not _is_cross_device(exc):
            raise
    try:
        shutil.copytree(source, target, symlinks=True)
    except OSError:
        shutil.rmtree(target, ignore_errors=True)
        raise
    try:
        shutil.rmtree(source)
    except OSError:
        _restore_tree(target, source)
        shutil.rmtree(target, ignore_errors=True)
        raise


def delete_version(path, kind, framework=None, version=None):
    """Permanently delete one validated version folder. Returns (ok, message).

    The folder is first renamed to a temporary sibling, so a locked folder
    is detected before any file is removed. If the recursive delete then
    fails, the temporary folder is renamed back to its original location.
    """
    ok, reason = validate_delete_path(path, kind, framework, version)
    if not ok:
        return False, reason
    normalised = os.path.normpath(os.path.abspath(path))
    parent = os.path.dirname(normalised)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    temp = os.path.join(parent, ".dotnet-scanner-deleting-" + os.path.basename(normalised) + "-" + stamp)
    try:
        os.rename(normalised, temp)
    except PermissionError:
        return False, (
            "Permission denied while deleting " + normalised +
            ". The folder may be in use, or Administrator rights are required "
            "to delete versions under Program Files."
        )
    except OSError as exc:
        return False, (
            "Could not delete " + normalised + " because a file is in use or locked ("
            + str(exc) + "). Nothing was removed."
        )
    try:
        shutil.rmtree(temp)
    except OSError as exc:
        restored = False
        try:
            os.rename(temp, normalised)
            restored = True
        except OSError:
            restored = False
        if restored:
            return False, (
                "Could not delete " + normalised + " because a file is in use or locked ("
                + str(exc) + "). The folder was restored to its original location."
            )
        return False, (
            "Could not delete " + normalised + " (" + str(exc) + "). Some files may remain at "
            + temp + "."
        )
    if os.path.exists(normalised):
        return False, "Folder still exists after deletion attempt: " + normalised
    return True, "Deleted " + normalised


# ---------------------------------------------------------------------------
# Safe delete: move version folders into a user-chosen staging folder and
# append a record to <staging>\dotnet-scanner-manifest.json so nothing is
# lost and the user can delete (or move back) later themselves.
# ---------------------------------------------------------------------------

MANIFEST_NAME = "dotnet-scanner-manifest.json"


def manifest_path(staging_root) -> str:
    return os.path.join(staging_root, MANIFEST_NAME)


def load_manifest(staging_root):
    """Read the staging manifest entries, or an empty list if unusable."""
    if not staging_root:
        return []
    path = manifest_path(staging_root)
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    if isinstance(data, dict):
        data = data.get("entries")
    if not isinstance(data, list):
        return []
    return [entry for entry in data if isinstance(entry, dict)]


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

    Returns (ok, message, entry_or_None, unmovable). Never overwrites: if
    the target already exists a timestamp suffix is added. If the source
    folder cannot be moved because a file is locked, it is restored in
    place and unmovable is True. Problems with the staging folder return
    unmovable=False so the user can simply choose another staging folder.
    """
    ok, reason = validate_delete_path(path, kind, framework, version)
    if not ok:
        return False, reason, None, False
    if not staging_root:
        return False, "No staging folder was selected.", None, False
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
    except OSError as exc:
        return False, (
            "Could not create the staging folder " + os.path.dirname(target) + " ("
            + str(exc) + "). Nothing was moved; choose another staging folder."
        ), None, False
    try:
        _move_with_rollback(path, target)
    except PermissionError:
        return False, (
            "Permission denied while moving " + path +
            ". The folder was left in place. It may be in use, or Administrator "
            "rights are required to move versions under Program Files."
        ), None, True
    except OSError as exc:
        return False, (
            "Could not move " + path + " because a file is in use or locked ("
            + str(exc) + "). The folder was restored to its original location."
        ), None, True
    if os.path.isdir(path):
        # If anything was left behind, put the full copy back and abort.
        _restore_tree(target, path)
        shutil.rmtree(target, ignore_errors=True)
        return False, (
            "Could not move " + path + " completely; the folder was restored to "
            "its original location."
        ), None, True
    entry = {
        "id": uuid4().hex,
        "action": "moved",
        "status": "moved",
        "moved_at": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "framework": framework or "",
        "version": version or "",
        "name": (framework + " " + version).strip() if kind == "runtime" else ("SDK " + str(version)).strip(),
        "original_path": os.path.abspath(path),
        "staged_path": os.path.abspath(target),
        "size_bytes": size,
        "restored_at": "",
        "note": "",
    }
    try:
        append_manifest(staging_root, entry)
    except OSError as exc:
        return False, (
            "Moved to " + target + " but could not update the manifest (" + str(exc) + "). "
            "The folder was moved; please note its new location."
        ), entry, False
    return True, "Moved " + os.path.abspath(path) + " -> " + os.path.abspath(target), entry, False


def restore_moved_entry(entry):
    """Move a staged folder back to its original path. Returns (ok, message)."""
    original = str(entry.get("original_path") or "")
    staged = str(entry.get("staged_path") or "")
    if not original or not staged:
        return False, "This history entry is missing the original or staged path."
    if not os.path.isdir(staged):
        return False, "The staged folder no longer exists: " + staged
    if os.path.exists(original):
        return False, "The original location already exists, so it cannot be restored: " + original
    try:
        os.makedirs(os.path.dirname(original), exist_ok=True)
        _move_with_rollback(staged, original)
    except PermissionError:
        return False, (
            "Permission denied while restoring " + staged + " -> " + original +
            ". The staged folder was left in place. Re-run as Administrator if needed."
        )
    except OSError as exc:
        return False, (
            "Could not restore " + staged + " -> " + original + " (" + str(exc) + "). "
            "The staged folder was left in place."
        )
    return True, "Restored " + staged + " -> " + original
