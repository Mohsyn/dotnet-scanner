import json
import os
import tempfile
import unittest

from dotnet_scanner.ignored import add_ignored, load_ignored, remove_ignored
from dotnet_scanner.models import IgnoredItem


class IgnoredStoreTests(unittest.TestCase):
    def test_add_load_remove_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ignored-items.json")
            item = IgnoredItem(kind="runtime", key="Microsoft.NETCore.App|8.0.2",
                               name="Microsoft.NETCore.App", path=r"C:\dotnet\shared\Microsoft.NETCore.App\8.0.2",
                               framework="Microsoft.NETCore.App", version="8.0.2")
            items, added = add_ignored(item, path)
            self.assertTrue(added)
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0].ignored_at)
            _items, added_again = add_ignored(item, path)
            self.assertFalse(added_again)
            loaded = load_ignored(path)
            self.assertEqual(loaded[0].key, "Microsoft.NETCore.App|8.0.2")
            with open(path, encoding="utf-8") as handle:
                raw = json.load(handle)
            self.assertEqual(raw[0]["version"], "8.0.2")
            kept = remove_ignored("runtime", "Microsoft.NETCore.App|8.0.2", path)
            self.assertEqual(kept, [])
            self.assertEqual(load_ignored(path), [])


if __name__ == "__main__":
    unittest.main()
