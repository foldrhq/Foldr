import errno
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from foldr.organizer import organize_folder


class TestFileMoves(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.locked = self.base / "locked.txt"
        self.locked.write_text("original")
        self.target = self.base / "Text_Data"

    def test_locked_file_does_not_stop_sorting_or_enter_history(self) -> None:
        other = self.base / "other.txt"
        other.write_text("other")
        rename = os.rename

        def rename_unlocked(src: Path, dst: Path) -> None:
            if Path(src) == self.locked:
                raise PermissionError(errno.EACCES, "File in use")
            rename(src, dst)

        with patch("os.rename", side_effect=rename_unlocked):
            result = organize_folder(self.base)

        self.assertEqual(self.locked.read_text(), "original")
        self.assertFalse((self.target / self.locked.name).exists())
        self.assertEqual((self.target / other.name).read_text(), "other")
        self.assertEqual([r.filename for r in result.records], [other.name])
        self.assertEqual(len(result.actions), 1)
        self.assertEqual(result.categories["Text & Data"], 1)
        self.assertEqual(result.other_files, 0)
        self.assertEqual(len(result.errors), 1)
        self.assertIn(self.locked.name, result.errors[0])

    def test_preview_does_not_try_to_move_files(self) -> None:
        with patch("os.rename") as rename:
            result = organize_folder(self.base, dry_run=True)
        rename.assert_not_called()
        self.assertEqual([r.filename for r in result.records], [self.locked.name])
        self.assertFalse(self.target.exists())

    def test_locked_file_with_existing_destination(self) -> None:
        self.target.mkdir()
        existing = self.target / self.locked.name
        existing.write_text("existing")
        with patch("os.rename", side_effect=PermissionError(errno.EACCES, "File in use")):
            result = organize_folder(self.base)

        self.assertEqual(existing.read_text(), "existing")
        self.assertEqual(self.locked.read_text(), "original")
        self.assertEqual(list(self.target.iterdir()), [existing])
        self.assertEqual(result.records, [])
        self.assertEqual(result.actions, [])
        self.assertEqual(len(result.errors), 1)

    def test_cross_device_move_still_copies_the_file(self) -> None:
        with patch("os.rename", side_effect=OSError(errno.EXDEV, "Cross-device move")):
            result = organize_folder(self.base)
        self.assertEqual((self.target / self.locked.name).read_text(), "original")
        self.assertFalse(self.locked.exists())
        self.assertEqual(len(result.records), 1)
