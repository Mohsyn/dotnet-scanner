import os
import tempfile
import unittest

from dotnet_scanner.deletion import delete_version, folder_size, validate_delete_path


class DeletionTests(unittest.TestCase):
    def _make_version_folder(self, tmp):
        folder = os.path.join(tmp, "dotnet", "shared", "Microsoft.NETCore.App", "8.0.2")
        os.makedirs(folder)
        with open(os.path.join(folder, "core.dll"), "wb") as handle:
            handle.write(b"x" * 1234)
        return folder

    def test_deletes_validated_version_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self._make_version_folder(tmp)
            ok, reason = validate_delete_path(folder, "runtime", "Microsoft.NETCore.App", "8.0.2")
            self.assertTrue(ok, reason)
            self.assertEqual(folder_size(folder), 1234)
            deleted, message = delete_version(folder, "runtime", "Microsoft.NETCore.App", "8.0.2")
            self.assertTrue(deleted, message)
            self.assertFalse(os.path.exists(folder))

    def test_refuses_arbitrary_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "Documents")
            os.makedirs(folder)
            deleted, _message = delete_version(folder, "runtime", "Microsoft.NETCore.App", "8.0.2")
            self.assertFalse(deleted)
            self.assertTrue(os.path.isdir(folder))


if __name__ == "__main__":
    unittest.main()
