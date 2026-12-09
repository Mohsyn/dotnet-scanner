"""Persistent app settings stored as JSON under %LOCALAPPDATA%\\DotnetScanner.

The only setting right now is the safe-delete staging folder. It defaults
to C:\\DotnetScannerStaging and is remembered whenever the user picks a
different folder, so the next safe delete opens with the same choice.
"""

from __future__ import annotations

import json
import os

DEFAULT_STAGING_DIR = r"C:\DotnetScannerStaging"


def config_dir() -> str:
    override = os.environ.get("DOTNET_SCANNER_CONFIG_DIR")
    if override:
        return override
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(local, "DotnetScanner")


def default_config_path() -> str:
    override = os.environ.get("DOTNET_SCANNER_CONFIG_PATH")
    if override:
        return override
    return os.path.join(config_dir(), "config.json")


def load_config(path=None) -> dict:
    path = path or default_config_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    staging = str(data.get("staging_dir") or "").strip()
    data["staging_dir"] = staging or DEFAULT_STAGING_DIR
    return data


def save_config(config: dict, path=None) -> str:
    path = path or default_config_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    os.replace(tmp, path)
    return path


def get_staging_dir(path=None) -> str:
    return str(load_config(path).get("staging_dir") or DEFAULT_STAGING_DIR)


def set_staging_dir(value: str, path=None) -> str:
    config = load_config(path)
    config["staging_dir"] = (value or "").strip() or DEFAULT_STAGING_DIR
    save_config(config, path)
    return config["staging_dir"]


def update_config(path=None, **values) -> dict:
    """Merge the given keys into config.json and return the new config."""
    config = load_config(path)
    config.update(values)
    save_config(config, path)
    return config
