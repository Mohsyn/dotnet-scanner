import os
import tempfile
import unittest

from dotnet_scanner.deletion import move_version, restore_moved_entry


class RestoreTests(unittest.TestCase):
    def _make_version_folder(self, tmp):
        folder = os.path.join(tmp, "dotnet", "shared", "Microsoft.NETCore.App", "8.0.2")
        os.makedirs(folder)
        with open(os.path.join(folder, "core.dll"), "wb") as handle:
            handle.write(b"x" * 100)
        return folder

    def test_move_then_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._make_version_folder(tmp)
            staging = os.path.join(tmp, "staging")
            ok, message, entry, _unmovable = move_version(folder, "runtime", "Microsoft.NETCore.App", "8.0.2", staging)
            self.assertTrue(ok, message)
            self.assertFalse(os.path.exists(folder))
            self.assertTrue(os.path.isdir(entry["staged_path"]))
            restored, restore_message = restore_moved_entry(entry)
            self.assertTrue(restored, restore_message)
            self.assertTrue(os.path.isdir(folder))
            self.assertFalse(os.path.exists(entry["staged_path"]))


if __name__ == "__main__":
    unittest.main()
