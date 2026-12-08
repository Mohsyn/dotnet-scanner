"""Run with:  python -m unittest discover -s tests -v   (PYTHONPATH=.)"""

import unittest

from dotnet_scanner.versions import resolve_requirement, tfm_to_framework_version, version_tuple

INSTALLED = ["6.0.36", "7.0.16", "8.0.2", "8.0.22", "8.0.31", "8.0.34", "10.0.12"]


class ResolveTests(unittest.TestCase):
    def test_minor_picks_lowest_patch_at_or_above(self):
        self.assertEqual(resolve_requirement("8.0.0", "Minor", INSTALLED), "8.0.2")

    def test_minor_picks_next_patch_above_request(self):
        self.assertEqual(resolve_requirement("8.0.5", "Minor", INSTALLED), "8.0.22")

    def test_minor_does_not_cross_major(self):
        self.assertIsNone(resolve_requirement("9.0.0", "Minor", INSTALLED))

    def test_latest_patch_picks_highest_same_channel(self):
        self.assertEqual(resolve_requirement("8.0.0", "LatestPatch", INSTALLED), "8.0.34")

    def test_latest_minor_picks_highest_same_major(self):
        self.assertEqual(
            resolve_requirement("8.0.0", "LatestMinor", ["8.0.2", "8.1.5", "10.0.12"]),
            "8.1.5",
        )

    def test_major_crosses_major_but_picks_lowest(self):
        self.assertEqual(resolve_requirement("8.0.0", "Major", ["7.0.16", "10.0.12"]), "10.0.12")

    def test_latest_major_picks_highest_overall(self):
        self.assertEqual(resolve_requirement("8.0.0", "LatestMajor", INSTALLED), "10.0.12")

    def test_disable_requires_exact(self):
        self.assertIsNone(resolve_requirement("8.0.0", "Disable", INSTALLED))
        self.assertEqual(resolve_requirement("8.0.22", "Disable", INSTALLED), "8.0.22")

    def test_default_policy_is_minor(self):
        self.assertEqual(resolve_requirement("8.0.0", "", INSTALLED), "8.0.2")

    def test_no_installed(self):
        self.assertIsNone(resolve_requirement("8.0.0", "Minor", []))


class TfmTests(unittest.TestCase):
    def test_modern_tfm(self):
        self.assertEqual(
            tfm_to_framework_version("net8.0"), ("Microsoft.NETCore.App", "8.0.0")
        )

    def test_windows_tfm(self):
        self.assertEqual(
            tfm_to_framework_version("net8.0-windows10.0.19041.0"),
            ("Microsoft.NETCore.App", "8.0.0"),
        )

    def test_old_core_tfm(self):
        self.assertEqual(
            tfm_to_framework_version("netcoreapp3.1"), ("Microsoft.NETCore.App", "3.1.0")
        )

    def test_classic_framework_is_not_dotnet_core(self):
        self.assertIsNone(tfm_to_framework_version("net48"))

    def test_version_tuple(self):
        self.assertLess(version_tuple("8.0.2"), version_tuple("8.0.22"))
        self.assertEqual(version_tuple("v8.0"), (8, 0, 0))


if __name__ == "__main__":
    unittest.main()
