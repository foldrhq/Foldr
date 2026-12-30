import errno
import os
from pathlib import Path
from unittest.mock import patch

from foldr.history import undo_operation
from foldr.organizer import organize_folder


def test_locked_file_does_not_stop_recursive_sort(tmp_path: Path) -> None:
    locked = tmp_path / "locked.txt"
    locked.write_text("in use")
    nested = tmp_path / "nested"
    nested.mkdir()
    other = nested / "other.txt"
    other.write_text("available")

    preview = organize_folder(tmp_path, recursive=True, dry_run=True)
    assert len(preview.records) == 2
    assert not (tmp_path / "Text_Data").exists()

    # Simulate a Windows file that can be read but cannot be renamed or deleted.
    rename = os.rename
    unlink = os.unlink

    def try_rename(src: str | Path, dst: str | Path) -> None:
        if Path(src) == locked:
            raise PermissionError(errno.EACCES, "in use", str(src))
        rename(src, dst)

    def try_unlink(src: str | Path) -> None:
        if Path(src) == locked:
            raise PermissionError(errno.EACCES, "in use", str(src))
        unlink(src)

    with patch("os.rename", try_rename), patch("os.unlink", try_unlink):
        result = organize_folder(tmp_path, recursive=True)

    assert locked.read_text() == "in use"
    assert not (tmp_path / "Text_Data" / locked.name).exists()
    assert len(result.errors) == 1 and locked.name in result.errors[0]
    assert [r.filename for r in result.records] == [other.name]
    assert len(result.actions) == sum(result.categories.values()) == 1
    assert result.other_files == 0
    assert Path(result.records[0].destination).read_text() == "available"

    undo = undo_operation(
        {
            "records": [vars(r) for r in result.records],
            "created_directories": result.created_directories,
        }
    )
    assert not undo.errors and not undo.skipped
    assert other.read_text() == "available"
    assert locked.read_text() == "in use"


def test_cross_device_move_still_copies_the_file(tmp_path: Path) -> None:
    source = tmp_path / "note.txt"
    source.write_text("hello")
    with patch("os.rename", side_effect=OSError(errno.EXDEV, "cross-device")):
        result = organize_folder(tmp_path)

    assert not source.exists()
    assert len(result.records) == 1
    assert Path(result.records[0].destination).read_text() == "hello"
