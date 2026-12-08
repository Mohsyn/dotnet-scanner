"""Cross-reference scanned apps against installed runtimes/SDKs."""

from __future__ import annotations

from dataclasses import dataclass, field

from .versions import resolve_requirement, runtime_key, tfm_to_framework_version, version_tuple


@dataclass
class UsageInfo:
    used_keys: set = field(default_factory=set)
    used_by: dict = field(default_factory=dict)
    # Per app index: list of (requirement, resolved_version_or_None)
    resolutions: list = field(default_factory=list)


def analyse(apps, runtimes) -> UsageInfo:
    installed_by_framework = {}
    for runtime in runtimes:
        installed_by_framework.setdefault(runtime.framework.lower(), []).append(runtime.version)

    info = UsageInfo()
    for app in apps:
        app_resolutions = []
        for requirement in app.requirements:
            versions = installed_by_framework.get(requirement.framework.lower(), [])
            resolved = resolve_requirement(requirement.version, requirement.roll_forward, versions)
            app_resolutions.append((requirement, resolved))
            if resolved:
                key = runtime_key(requirement.framework, resolved)
                info.used_keys.add(key)
                info.used_by[key] = info.used_by.get(key, 0) + 1
        info.resolutions.append(app_resolutions)
    return info


def apps_targeting_band(sdk_version: str, apps) -> int:
    """How many scanned apps target the SDK feature band (major.minor).

    Informational only: a deployed app targeting net8.0 runs against the
    8.0 runtime; it does not need the 8.0 SDK. SDK usage therefore cannot
    be proven from a deployed-app scan, which is why SDKs are reported
    separately with an Unknown status rather than marked safe to delete.
    """
    band = version_tuple(sdk_version)[:2]
    count = 0
    for app in apps:
        for requirement in app.requirements:
            if requirement.framework.lower() == "microsoft.netcore.app":
                if version_tuple(requirement.version)[:2] == band:
                    count += 1
                    break
    return count
