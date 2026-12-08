"""Enumerate installed .NET runtimes and SDKs on Windows.

Two sources are merged:
1. The dotnet CLI:  dotnet --list-runtimes / --list-sdks
2. Folder scan of known dotnet roots (shared/ and sdk/ subfolders).
Folder scan is what supplies a concrete deletable folder path and also
catches user-local installs the CLI might miss (and vice versa).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess

from .models import InstalledRuntime, InstalledSdk
from .versions import version_tuple

_RUNTIME_LINE = re.compile(r"^\s*([A-Za-z0-9_.]+)\s+([0-9][^\s\[]*)\s+\[(.+)\]\s*$")
_SDK_LINE = re.compile(r"^\s*([0-9][^\s\[]*)\s+\[(.+)\]\s*$")


def parse_cli_runtimes(output: str):
    rows = []
    for line in output.splitlines():
        match = _RUNTIME_LINE.match(line)
        if match:
            framework, version, base = match.groups()
            rows.append((framework, version, os.path.join(base.strip(), version)))
    return rows


def parse_cli_sdks(output: str):
    rows = []
    for line in output.splitlines():
        match = _SDK_LINE.match(line)
        if match:
            version, base = match.groups()
            rows.append((version, os.path.join(base.strip(), version)))
    return rows


def _find_dotnet() -> str:
    found = shutil.which("dotnet")
    if found:
        return found
    candidate = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "dotnet", "dotnet.exe")
    return candidate if os.path.exists(candidate) else ""


def _run_list(kind: str) -> str:
    exe = _find_dotnet()
    if not exe:
        return ""
    try:
        kwargs = {}
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if creationflags:
            kwargs["creationflags"] = creationflags
        result = subprocess.run(
            [exe, "--list-" + kind],
            capture_output=True,
            text=True,
            timeout=20,
            **kwargs,
        )
        return result.stdout or ""
    except Exception:
        return ""


def dotnet_roots(drives=None):
    """Known dotnet install roots, existing or not (existence checked later)."""
    candidates = []
    env_root = os.environ.get("DOTNET_ROOT")
    if env_root:
        candidates.append(env_root)
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    candidates.append(os.path.join(program_files, "dotnet"))
    candidates.append(os.path.join(program_files_x86, "dotnet"))
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(os.path.join(local_app_data, "Microsoft", "dotnet"))
    for drive in drives or []:
        candidates.append(os.path.join(drive, "Program Files", "dotnet"))
        candidates.append(os.path.join(drive, "Program Files (x86)", "dotnet"))
    seen = set()
    roots = []
    for candidate in candidates:
        key = os.path.normpath(candidate).lower()
        if key not in seen:
            seen.add(key)
            roots.append(os.path.normpath(candidate))
    return roots


def enumerate_installed(drives=None):
    """Return (runtimes, sdks) merged from the CLI and a folder scan."""
    runtimes = {}
    sdks = {}

    def add_runtime(framework, version, path, source):
        key = (framework.strip().lower(), version_tuple(version))
        existing = runtimes.get(key)
        if existing is None:
            runtimes[key] = InstalledRuntime(framework, version, path, source)
        else:
            existing.source = _merge_source(existing.source, source)
            if not existing.path and path:
                existing.path = path

    def add_sdk(version, path, source):
        key = version_tuple(version)
        existing = sdks.get(key)
        if existing is None:
            sdks[key] = InstalledSdk(version, path, source)
        else:
            existing.source = _merge_source(existing.source, source)
            if not existing.path and path:
                existing.path = path

    for framework, version, path in parse_cli_runtimes(_run_list("runtimes")):
        add_runtime(framework, version, path, "dotnet CLI")
    for version, path in parse_cli_sdks(_run_list("sdks")):
        add_sdk(version, path, "dotnet CLI")

    for root in dotnet_roots(drives):
        shared = os.path.join(root, "shared")
        if os.path.isdir(shared):
            for framework in _child_dirs(shared):
                for version in _child_dirs(os.path.join(shared, framework)):
                    add_runtime(framework, version, os.path.join(shared, framework, version), "folder scan")
        sdk_dir = os.path.join(root, "sdk")
        if os.path.isdir(sdk_dir):
            for version in _child_dirs(sdk_dir):
                add_sdk(version, os.path.join(sdk_dir, version), "folder scan")

    runtime_list = sorted(runtimes.values(), key=lambda r: (r.framework.lower(), version_tuple(r.version)))
    sdk_list = sorted(sdks.values(), key=lambda s: version_tuple(s.version))
    return runtime_list, sdk_list


def _merge_source(first: str, second: str) -> str:
    parts = []
    for source in (first, second):
        for piece in source.split("; "):
            piece = piece.strip()
            if piece and piece not in parts:
                parts.append(piece)
    return "; ".join(parts)


def _child_dirs(path: str):
    try:
        names = os.listdir(path)
    except OSError:
        return []
    return sorted(
        (name for name in names if os.path.isdir(os.path.join(path, name))),
        key=lambda n: version_tuple(n) if n[:1].isdigit() else (9999, n),
    )
