import os
import tempfile
import unittest

from dotnet_scanner.results import load_results, save_results


class ResultsTests(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "last-scan.json")
            apps = [{"folder": os.path.join(tmp, "app"), "name": "app", "requirements": []}]
            save_results(apps, ["C:\\"], "complete", path)
            loaded = load_results(path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["roots"], ["C:\\"])
            self.assertEqual(loaded["apps"][0]["name"], "app")
            self.assertEqual(loaded["scan_state"], "complete")


if __name__ == "__main__":
    unittest.main()
