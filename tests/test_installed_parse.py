import unittest

from dotnet_scanner.installed import parse_cli_runtimes, parse_cli_sdks
from dotnet_scanner.deletion import validate_delete_path

RUNTIMES = (
    "Microsoft.AspNetCore.App 7.0.16 [C:\\Program Files\\dotnet\\shared\\Microsoft.AspNetCore.App]\n"
    "Microsoft.NETCore.App 8.0.2 [C:\\Program Files\\dotnet\\shared\\Microsoft.NETCore.App]\n"
    "Microsoft.WindowsDesktop.App 10.0.12 [C:\\Program Files\\dotnet\\shared\\Microsoft.WindowsDesktop.App]\n"
)

SDKS = (
    "8.0.319 [C:\\Program Files\\dotnet\\sdk]\n"
    "10.0.401 [C:\\Program Files\\dotnet\\sdk]\n"
    "blah not a version\n"
)


class ParseTests(unittest.TestCase):
    def test_runtimes(self):
        rows = parse_cli_runtimes(RUNTIMES)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][0], "Microsoft.NETCore.App")
        self.assertEqual(rows[1][1], "8.0.2")
        self.assertTrue(rows[1][2].endswith("Microsoft.NETCore.App\\8.0.2"))

    def test_sdks(self):
        rows = parse_cli_sdks(SDKS)
        self.assertEqual([r[0] for r in rows], ["8.0.319", "10.0.401"])

    def test_guard_rejects_non_version_folder(self):
        ok, _reason = validate_delete_path(
            r"C:\Users\someone\Documents", "runtime", "Microsoft.NETCore.App", "8.0.2"
        )
        self.assertFalse(ok)

    def test_guard_rejects_wrong_version(self):
        ok, _reason = validate_delete_path(
            r"C:\Program Files\dotnet\shared\Microsoft.NETCore.App\8.0.2",
            "runtime",
            "Microsoft.NETCore.App",
            "8.0.99",
        )
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
