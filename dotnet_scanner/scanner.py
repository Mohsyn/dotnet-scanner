r"""Scan drives for deployed .NET applications.

A deployed app is recognised by, in priority order:
1. A *.runtimeconfig.json next to an apphost .exe (framework-dependent).
2. A *.deps.json next to a matching .exe/.dll.
3. A standalone .exe whose embedded bundle names its target framework
   (single-file publish). This is a byte-pattern probe, so it is slower
   and labelled as such in the UI detection column.

The dotnet install store itself (dotnet\shared, dotnet\sdk, dotnet\packs,
dotnet\host) is pruned so installed runtimes are not reported as apps.
Symlinks are not followed, so link loops cannot hang the scan.
NativeAOT executables need no runtime and have none of the markers
above; they are intentionally not reported as needing a runtime.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import string
from dataclasses import dataclass

from .models import AppRequirement, DotNetApp
from .versions import tfm_to_framework_version

_ALWAYS_SKIP_DIRS = {"$recycle.bin", "system volume information", "recovery"}
_DOTNET_STORE_DIRS = {"shared", "sdk", "packs", "host", "templates"}
_SINGLE_FILE_PATTERN = re.compile(rb"\.NETCoreApp,Version=v([0-9]+\.[0-9]+)")
_CHUNK = 1024 * 1024


@dataclass
class ScanOptions:
    skip_windows: bool = True
    probe_single_file: bool = True
    probe_max_mb: int = 256
    ignored_folders: object = None  # set of normalised lowercase abs paths to prune


@dataclass
class DriveInfo:
    root: str
    drive_type: str
    total_bytes: int = 0
    free_bytes: int = 0


def enumerate_fixed_drives():
    drives = []
    mask = 0
    get_logical_drives = None
    get_drive_type = None
    if os.name == "nt":
        try:
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            get_logical_drives = kernel32.GetLogicalDrives
            get_drive_type = kernel32.GetDriveTypeW
            mask = int(get_logical_drives())
        except Exception:
            get_logical_drives = None
            get_drive_type = None
    letters = string.ascii_uppercase
    for index, letter in enumerate(letters):
        if mask and not (mask >> index) & 1:
            continue
        root = letter + ":\\"
        if mask:
            drive_type_id = int(get_drive_type(root)) if get_drive_type else 0
            if drive_type_id != 3:  # DRIVE_FIXED
                continue
            type_name = "Fixed"
        else:
            if not os.path.exists(root):
                continue
            drive_type_id = 3
            type_name = "Fixed"
        total = 0
        free = 0
        try:
            usage = shutil.disk_usage(root)
            total, free = usage.total, usage.free
        except OSError:
            pass
        drives.append(DriveInfo(root=root, drive_type=type_name, total_bytes=total, free_bytes=free))
    return drives


def scan_paths(roots, options=None, progress=None, cancel=None):
    """Walk each root and return a list of DotNetApp. progress(msg, folders)."""
    options = options or ScanOptions()
    apps = []
    folders_visited = 0

    def cancelled() -> bool:
        return cancel is not None and cancel.is_set()

    for root in roots:
        if cancelled():
            break
        root_abs = os.path.abspath(root)
        for dirpath, dirnames, filenames in os.walk(root_abs, onerror=lambda _e: None):
            if cancelled():
                return apps
            dirnames[:] = [
                name
                for name in sorted(dirnames)
                if not _should_skip_dir(dirpath, root_abs, name, options)
            ]
            folders_visited += 1
            if progress is not None and folders_visited % 200 == 0:
                progress("Scanned {:,} folders under {}".format(folders_visited, root_abs), folders_visited)
            try:
                found = _apps_in_folder(dirpath, filenames, options, cancelled)
            except Exception:
                found = []
            apps.extend(found)
    return apps


def _should_skip_dir(parent: str, root: str, name: str, options) -> bool:
    ignored = getattr(options, "ignored_folders", None)
    if ignored:
        candidate = os.path.normpath(os.path.join(parent, name)).lower()
        if candidate in ignored:
            return True
    lowered = name.lower()
    if lowered in _ALWAYS_SKIP_DIRS:
        return True
    if options.skip_windows and os.path.abspath(parent) == root and lowered == "windows":
        return True
    if lowered in _DOTNET_STORE_DIRS and os.path.basename(parent).lower() == "dotnet":
        return True
    return False


def _apps_in_folder(folder, filenames, options, cancelled):
    lower_names = {}
    for filename in filenames:
        lower_names[filename.lower()] = filename

    runtimeconfigs = sorted(f for f in filenames if f.lower().endswith(".runtimeconfig.json"))
    if runtimeconfigs:
        apps = []
        for filename in runtimeconfigs:
            app = _parse_runtimeconfig(folder, filename, filenames, lower_names)
            if app is not None:
                apps.append(app)
        return apps

    deps_files = sorted(f for f in filenames if f.lower().endswith(".deps.json"))
    if deps_files:
        apps = []
        for filename in deps_files:
            app = _parse_deps(folder, filename, filenames, lower_names)
            if app is not None:
                apps.append(app)
        if apps:
            return apps

    if options.probe_single_file:
        apps = []
        for filename in sorted(filenames):
            if cancelled():
                break
            if not filename.lower().endswith(".exe"):
                continue
            app = _probe_single_file(folder, filename, options.probe_max_mb)
            if app is not None:
                apps.append(app)
        return apps
    return []


def _parse_runtimeconfig(folder, filename, filenames, lower_names):
    path = os.path.join(folder, filename)
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except Exception:
        return None
    runtime_options = data.get("runtimeOptions") or {}
    tfm = str(runtime_options.get("tfm") or "")
    roll_forward = str(runtime_options.get("rollForward") or "Minor")
    requirements = []
    framework = runtime_options.get("framework")
    if isinstance(framework, dict) and framework.get("name"):
        requirements.append(
            AppRequirement(str(framework["name"]), str(framework.get("version") or "0.0.0"), roll_forward)
        )
    frameworks = runtime_options.get("frameworks")
    if isinstance(frameworks, list):
        for entry in frameworks:
            if isinstance(entry, dict) and entry.get("name"):
                requirements.append(
                    AppRequirement(str(entry["name"]), str(entry.get("version") or "0.0.0"), roll_forward)
                )
    if not requirements and tfm:
        mapped = tfm_to_framework_version(tfm)
        if mapped:
            requirements.append(AppRequirement(mapped[0], mapped[1], roll_forward))
    if not requirements:
        return None
    base = filename[: -len(".runtimeconfig.json")]
    exe_name = lower_names.get((base + ".exe").lower(), "")
    if not exe_name:
        exes = [f for f in filenames if f.lower().endswith(".exe")]
        exe_name = exes[0] if len(exes) == 1 else ""
    deps_name = lower_names.get((base + ".deps.json").lower(), "")
    return DotNetApp(
        folder=folder,
        name=base,
        requirements=requirements,
        tfm=tfm,
        detection="runtimeconfig.json",
        executable_path=os.path.join(folder, exe_name) if exe_name else "",
        runtimeconfig_path=path,
        deps_path=os.path.join(folder, deps_name) if deps_name else "",
    )


def _parse_deps(folder, filename, filenames, lower_names):
    base = filename[: -len(".deps.json")]
    exe_name = lower_names.get((base + ".exe").lower(), "")
    dll_name = lower_names.get((base + ".dll").lower(), "")
    if not exe_name and not dll_name:
        return None
    path = os.path.join(folder, filename)
    tfm = ""
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        tfm = _tfm_from_deps(data)
    except Exception:
        return None
    mapped = tfm_to_framework_version(tfm) if tfm else None
    if not mapped:
        return None
    return DotNetApp(
        folder=folder,
        name=base,
        requirements=[AppRequirement(mapped[0], mapped[1], "Minor")],
        tfm=tfm,
        detection="deps.json",
        executable_path=os.path.join(folder, exe_name) if exe_name else "",
        deps_path=path,
    )


def _tfm_from_deps(data) -> str:
    target = data.get("runtimeTarget") or {}
    name = str(target.get("name") or "")
    version = _version_after_v(name)
    if version:
        return "net" + version
    targets = data.get("targets") or {}
    for key in targets.keys():
        version = _version_after_v(str(key))
        if version:
            return "net" + version
    return ""


def _version_after_v(text: str) -> str:
    match = re.search(r"Version=v([0-9]+\.[0-9]+)", text)
    return match.group(1) if match else ""


def _probe_single_file(folder, filename, max_mb=256):
    path = os.path.join(folder, filename)
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    return _probe_path(path, size, max_mb)


def _probe_path(path, size, max_mb=256):
    if size < 1024 or size > max_mb * 1024 * 1024:
        return None
    tail = b""
    try:
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(_CHUNK)
                if not chunk:
                    break
                match = _SINGLE_FILE_PATTERN.search(tail + chunk)
                if match:
                    version = match.group(1).decode("ascii", "ignore")
                    mapped = tfm_to_framework_version("net" + version)
                    if not mapped:
                        return None
                    folder = os.path.dirname(path)
                    base = os.path.splitext(os.path.basename(path))[0]
                    return DotNetApp(
                        folder=folder,
                        name=base,
                        requirements=[AppRequirement(mapped[0], mapped[1], "Minor")],
                        tfm="net" + version,
                        detection="single-file .exe (embedded pattern)",
                        executable_path=path,
                    )
                tail = (tail + chunk)[-128:]
    except OSError:
        return None
    return None
