import json
import os
import tempfile
import unittest

from dotnet_scanner.scanner import ScanOptions, scan_paths


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class ScannerTests(unittest.TestCase):
    def test_finds_deployed_apps_and_ignores_the_dotnet_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Framework-dependent deployed app
            _write(
                os.path.join(tmp, "MyApp", "MyApp.runtimeconfig.json"),
                json.dumps(
                    {
                        "runtimeOptions": {
                            "tfm": "net8.0",
                            "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.0"},
                        }
                    }
                ),
            )
            _write(os.path.join(tmp, "MyApp", "MyApp.exe"), "fake")
            _write(os.path.join(tmp, "MyApp", "MyApp.deps.json"), "{}")

            # deps.json-only app
            _write(
                os.path.join(tmp, "OtherApp", "OtherApp.deps.json"),
                json.dumps(
                    {
                        "runtimeTarget": {"name": ".NETCoreApp,Version=v7.0"},
                        "targets": {".NETCoreApp,Version=v7.0": {}},
                    }
                ),
            )
            _write(os.path.join(tmp, "OtherApp", "OtherApp.exe"), "fake")

            # Inside a fake dotnet store: must be ignored
            _write(
                os.path.join(
                    tmp, "dotnet", "shared", "Microsoft.NETCore.App", "8.0.2", "Fake.runtimeconfig.json"
                ),
                json.dumps(
                    {
                        "runtimeOptions": {
                            "tfm": "net8.0",
                            "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.0"},
                        }
                    }
                ),
            )

            # Plain native exe: must be ignored
            _write(os.path.join(tmp, "Native", "tool.exe"), "not a dotnet app")

            apps = scan_paths(
                [tmp],
                ScanOptions(skip_windows=False, probe_single_file=False),
            )
            names = sorted(app.name for app in apps)
            self.assertEqual(names, ["MyApp", "OtherApp"])
            by_name = {app.name: app for app in apps}
            self.assertEqual(by_name["MyApp"].requirements[0].version, "8.0.0")
            self.assertEqual(by_name["MyApp"].detection, "runtimeconfig.json")
            self.assertEqual(by_name["OtherApp"].requirements[0].version, "7.0.0")
            self.assertEqual(by_name["OtherApp"].detection, "deps.json")


    def test_single_file_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = b"MZ" + b" " * 2048 + b".NETCoreApp,Version=v8.0" + b" " * 512
            path = os.path.join(tmp, "SingleApp.exe")
            with open(path, "wb") as handle:
                handle.write(payload)
            apps = scan_paths(
                [tmp],
                ScanOptions(skip_windows=False, probe_single_file=True),
            )
            self.assertEqual(len(apps), 1)
            self.assertEqual(apps[0].name, "SingleApp")
            self.assertEqual(apps[0].requirements[0].version, "8.0.0")
            self.assertIn("single-file", apps[0].detection)

    def test_ignored_folder_is_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write(
                os.path.join(tmp, "IgnoredApp", "IgnoredApp.runtimeconfig.json"),
                json.dumps(
                    {
                        "runtimeOptions": {
                            "tfm": "net8.0",
                            "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.0"},
                        }
                    }
                ),
            )
            ignored = {os.path.normpath(os.path.join(tmp, "IgnoredApp")).lower()}
            apps = scan_paths(
                [tmp],
                ScanOptions(skip_windows=False, probe_single_file=False, ignored_folders=ignored),
            )
            self.assertEqual(apps, [])

if __name__ == "__main__":
    unittest.main()
