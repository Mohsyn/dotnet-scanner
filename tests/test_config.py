import os
import tempfile
import unittest

from dotnet_scanner.config import DEFAULT_STAGING_DIR, get_staging_dir, load_config, set_staging_dir


class ConfigTests(unittest.TestCase):
    def test_default_staging_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            self.assertEqual(load_config(path)["staging_dir"], DEFAULT_STAGING_DIR)
            self.assertEqual(get_staging_dir(path), DEFAULT_STAGING_DIR)

    def test_staging_dir_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            chosen = os.path.join(tmp, "my staging")
            self.assertEqual(set_staging_dir(chosen, path), chosen)
            self.assertEqual(get_staging_dir(path), chosen)


if __name__ == "__main__":
    unittest.main()
