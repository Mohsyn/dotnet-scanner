"""Shared data models for Dotnet Scanner."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppRequirement:
    framework: str
    version: str
    roll_forward: str = "Minor"


@dataclass
class DotNetApp:
    folder: str
    name: str
    requirements: list = field(default_factory=list)
    tfm: str = ""
    detection: str = ""
    executable_path: str = ""
    runtimeconfig_path: str = ""
    deps_path: str = ""


@dataclass
class InstalledRuntime:
    framework: str
    version: str
    path: str
    source: str = ""


@dataclass
class InstalledSdk:
    version: str
    path: str
    source: str = ""

    @property
    def band(self) -> str:
        parts = self.version.split("-")[0].split(".")
        return ".".join(parts[:2]) if len(parts) >= 2 else self.version


@dataclass
class IgnoredItem:
    """Something the user chose to ignore from future searches."""

    kind: str  # "app" | "runtime" | "sdk"
    key: str  # app folder path | "framework|version" | sdk version
    name: str = ""
    path: str = ""
    framework: str = ""
    version: str = ""
    ignored_at: str = ""
    app_snapshot: dict = None

    def to_dict(self):
        return {
            "kind": self.kind,
            "key": self.key,
            "name": self.name,
            "path": self.path,
            "framework": self.framework,
            "version": self.version,
            "ignored_at": self.ignored_at,
            "app_snapshot": self.app_snapshot,
        }

    @staticmethod
    def from_dict(data):
        return IgnoredItem(
            kind=str(data.get("kind") or ""),
            key=str(data.get("key") or ""),
            name=str(data.get("name") or ""),
            path=str(data.get("path") or ""),
            framework=str(data.get("framework") or ""),
            version=str(data.get("version") or ""),
            ignored_at=str(data.get("ignored_at") or ""),
            app_snapshot=data.get("app_snapshot"),
        )

