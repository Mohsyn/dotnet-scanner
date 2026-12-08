import csv
import json
import os
import tempfile
import unittest

from dotnet_scanner.exporter import write_csv_report, write_json_report


REPORT = {
    "apps": [
        {
            "name": "MyApp",
            "folder": r"C:\Apps\MyApp",
            "tfm": "net8.0",
            "detection": "runtimeconfig.json",
            "executable": r"C:\Apps\MyApp\MyApp.exe",
            "requirements": [
                {
                    "framework": "Microsoft.NETCore.App",
                    "requested_version": "8.0.0",
                    "roll_forward": "Minor",
                    "status": "Resolved to 8.0.2",
                }
            ],
        }
    ],
    "runtimes": [
        {
            "framework": "Microsoft.NETCore.App",
            "version": "8.0.2",
            "status": "In use",
            "used_by": "1",
            "path": r"C:\Program Files\dotnet\shared\Microsoft.NETCore.App\8.0.2",
            "source": "dotnet CLI",
        }
    ],
    "sdks": [
        {
            "version": "8.0.319",
            "band": "8.0",
            "apps_targeting_band": "1",
            "status": "Unknown",
            "path": r"C:\Program Files\dotnet\sdk\8.0.319",
            "source": "dotnet CLI",
        }
    ],
}


class ExporterTests(unittest.TestCase):
    def test_json_and_csv_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            json_path = os.path.join(tmp, "report.json")
            csv_path = os.path.join(tmp, "report.csv")
            write_json_report(REPORT, json_path)
            write_csv_report(REPORT, csv_path)
            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(data["apps"][0]["name"], "MyApp")
            with open(csv_path, encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([r["Kind"] for r in rows], ["Application", "Runtime", "SDK"])
            self.assertEqual(rows[1]["Status"], "In use")


if __name__ == "__main__":
    unittest.main()
