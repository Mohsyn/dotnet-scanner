import os
import tempfile
import unittest

from dotnet_scanner.history import add_history_entry, load_history, new_entry, update_history_entry


class HistoryTests(unittest.TestCase):
    def test_add_update_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "history.json")
            entry = new_entry(
                "moved", "runtime", "Microsoft.NETCore.App", "8.0.2",
                "Microsoft.NETCore.App 8.0.2",
                os.path.join(tmp, "dotnet", "shared", "Microsoft.NETCore.App", "8.0.2"),
                os.path.join(tmp, "staging", "Microsoft.NETCore.App", "8.0.2"),
                size_bytes=1234,
            )
            entries = add_history_entry(entry, path)
            self.assertEqual(len(entries), 1)
            self.assertTrue(entry["id"])
            self.assertEqual(entry["status"], "moved")
            update_history_entry(entry["id"], path=path, status="restored")
            loaded = load_history(path)
            self.assertEqual(loaded[0]["status"], "restored")


if __name__ == "__main__":
    unittest.main()
