import json
import os
import tempfile
import unittest

from dotnet_scanner.deletion import MANIFEST_NAME, append_manifest, move_version


class StagingMoveTests(unittest.TestCase):
    def _make_version_folder(self, tmp):
        folder = os.path.join(tmp, "dotnet", "shared", "Microsoft.NETCore.App", "8.0.2")
        os.makedirs(folder)
        with open(os.path.join(folder, "core.dll"), "wb") as handle:
            handle.write(b"x" * 100)
        return folder

    def test_move_and_manifest_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            source_root = os.path.join(tmp, "install")
            folder = self._make_version_folder(source_root)
            staging = os.path.join(tmp, "staging")
            ok, message, entry, _unmovable = move_version(folder, "runtime", "Microsoft.NETCore.App", "8.0.2", staging)
            self.assertTrue(ok, message)
            self.assertFalse(os.path.exists(folder))
            staged = entry["staged_path"]
            self.assertTrue(os.path.isdir(staged))
            self.assertEqual(entry["size_bytes"], 100)
            self.assertEqual(entry["original_path"], os.path.abspath(folder))
            manifest = os.path.join(staging, MANIFEST_NAME)
            with open(manifest, encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(len(data), 1)
            append_manifest(staging, {"kind": "sdk", "version": "8.0.319"})
            with open(manifest, encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(len(data), 2)
            self.assertEqual(data[1]["version"], "8.0.319")

    def test_move_refuses_arbitrary_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "Documents")
            os.makedirs(folder)
            ok, _message, entry, _unmovable = move_version(folder, "runtime", "Microsoft.NETCore.App", "8.0.2", os.path.join(tmp, "staging"))
            self.assertFalse(ok)
            self.assertIsNone(entry)
            self.assertTrue(os.path.isdir(folder))


if __name__ == "__main__":
    unittest.main()
