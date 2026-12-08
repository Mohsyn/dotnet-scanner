"""Version parsing and .NET host roll-forward resolution.

Pure logic (no UI, no I/O) so it can be unit-tested directly.

A deployed framework-dependent app requests a framework version in its
.runtimeconfig.json (usually x.y.0) plus a rollForward policy. At launch
the .NET host picks an installed version according to that policy.
Exact matching here means the concrete installed version the host would
actually select for at least one scanned app. An installed runtime is a
deletion candidate only if NO scanned app resolves to it. Example: with
8.0.2, 8.0.22, 8.0.31, 8.0.34 installed and an app requesting 8.0.0 with
the default Minor policy, the app resolves to 8.0.2 (lowest at-or-above
request within the same major), so 8.0.2 is in use and the other patches
are candidates. Deleting any candidate cannot break that app because it
rolls forward to the lowest remaining patch.
"""

from __future__ import annotations

import re
from typing import Optional


def version_tuple(version: str) -> tuple:
    core = version.strip().lstrip("vV")
    core = core.split("-")[0].split("+")[0]
    parts = []
    for piece in core.split("."):
        match = re.match(r"\d+", piece)
        parts.append(int(match.group()) if match else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def resolve_requirement(requested, roll_forward, installed_versions):
    if not installed_versions:
        return None
    by_tuple = {}
    for version in installed_versions:
        by_tuple.setdefault(version_tuple(version), version)
    ordered = [by_tuple[key] for key in sorted(by_tuple)]
    req = version_tuple(requested)
    at_or_above = [v for v in ordered if version_tuple(v) >= req]
    same_major = [v for v in at_or_above if version_tuple(v)[0] == req[0]]
    same_channel = [v for v in same_major if version_tuple(v)[:2] == req[:2]]
    policy = (roll_forward or "Minor").strip().lower()
    if policy == "disable":
        for version in ordered:
            if version_tuple(version) == req:
                return version
        return None
    if policy == "latestpatch":
        return same_channel[-1] if same_channel else None
    if policy == "latestminor":
        return same_major[-1] if same_major else None
    if policy == "major":
        return at_or_above[0] if at_or_above else None
    if policy == "latestmajor":
        return at_or_above[-1] if at_or_above else None
    return same_major[0] if same_major else None


def tfm_to_framework_version(tfm: str):
    moniker = tfm.strip().lower()
    if moniker.startswith("netstandard"):
        rest = moniker[len("netstandard"):]
        return ("NETStandard.Library", _padded(rest))
    if moniker.startswith("netcoreapp"):
        rest = moniker[len("netcoreapp"):].split("-")[0]
        return ("Microsoft.NETCore.App", _padded(rest))
    if moniker.startswith("net"):
        rest = moniker[3:].split("-")[0]
        if not rest[:1].isdigit() or "." not in rest:
            return None
        return ("Microsoft.NETCore.App", _padded(rest))
    return None


def _padded(version: str) -> str:
    parts = version_tuple(version)
    return ".".join(str(p) for p in parts[:3])


def runtime_key(framework: str, version: str) -> tuple:
    return (framework.strip().lower(), version_tuple(version))
