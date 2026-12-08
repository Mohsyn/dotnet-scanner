"""Export a scan report as JSON (structured) or CSV (flat rows)."""

from __future__ import annotations

import csv
import json


def write_json_report(report, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def write_csv_report(report, path):
    rows = []
    for app in report.get("apps", []):
        for req in app.get("requirements", []):
            rows.append(
                {
                    "Kind": "Application",
                    "Name": app.get("name", ""),
                    "Framework": req.get("framework", ""),
                    "Version": req.get("requested_version", ""),
                    "Status": req.get("status", ""),
                    "Path": app.get("folder", ""),
                    "Detail": "tfm={}; detection={}; executable={}; rollForward={}".format(
                        app.get("tfm", ""),
                        app.get("detection", ""),
                        app.get("executable", ""),
                        req.get("roll_forward", ""),
                    ),
                }
            )
    for runtime in report.get("runtimes", []):
        rows.append(
            {
                "Kind": "Runtime",
                "Name": runtime.get("framework", ""),
                "Framework": runtime.get("framework", ""),
                "Version": runtime.get("version", ""),
                "Status": runtime.get("status", ""),
                "Path": runtime.get("path", ""),
                "Detail": "used_by={}; source={}".format(
                    runtime.get("used_by", ""), runtime.get("source", "")
                ),
            }
        )
    for sdk in report.get("sdks", []):
        rows.append(
            {
                "Kind": "SDK",
                "Name": "SDK " + str(sdk.get("version", "")),
                "Framework": "",
                "Version": sdk.get("version", ""),
                "Status": sdk.get("status", ""),
                "Path": sdk.get("path", ""),
                "Detail": "band={}; apps_targeting_band={}; source={}".format(
                    sdk.get("band", ""), sdk.get("apps_targeting_band", ""), sdk.get("source", "")
                ),
            }
        )

    for item in report.get("ignored", []):
        rows.append(
            {
                "Kind": "Ignored",
                "Name": item.get("name", ""),
                "Framework": item.get("framework", ""),
                "Version": item.get("version", ""),
                "Status": "Ignored (" + str(item.get("kind", "")) + ")",
                "Path": item.get("path", ""),
                "Detail": "ignored_at={}".format(item.get("ignored_at", "")),
            }
        )
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["Kind", "Name", "Framework", "Version", "Status", "Path", "Detail"]
        )
        writer.writeheader()
        writer.writerows(rows)
