from pathlib import Path

from app.services.scan_fingerprint import (
    fingerprint_entries,
    folder_fingerprint,
    stat_entry,
)

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_order_independent():
    entries_a = [("A", 10, 1), ("B", 20, 2), ("C", 30, 3)]
    entries_b = [("C", 30, 3), ("A", 10, 1), ("B", 20, 2)]
    assert fingerprint_entries(entries_a) == fingerprint_entries(entries_b)


def test_size_change_changes_hash():
    base = [("A", 10, 1), ("B", 20, 2)]
    changed = [("A", 11, 1), ("B", 20, 2)]
    assert fingerprint_entries(base) != fingerprint_entries(changed)


def test_mtime_change_changes_hash():
    base = [("A", 10, 1), ("B", 20, 2)]
    changed = [("A", 10, 999), ("B", 20, 2)]
    assert fingerprint_entries(base) != fingerprint_entries(changed)


def test_name_change_changes_hash():
    base = [("A", 10, 1), ("B", 20, 2)]
    changed = [("A", 10, 1), ("Z", 20, 2)]
    assert fingerprint_entries(base) != fingerprint_entries(changed)


def test_empty_folder_is_stable_and_matches_empty_hash(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()

    first = folder_fingerprint(folder)
    second = folder_fingerprint(folder)

    assert first == second
    assert first == EMPTY_SHA256
    assert fingerprint_entries([]) == EMPTY_SHA256


def test_stat_entry_missing_path_returns_none(tmp_path):
    missing = tmp_path / "does-not-exist"
    assert stat_entry(missing) is None


def test_hidden_entries_are_skipped(tmp_path):
    folder = tmp_path / "folder"
    folder.mkdir()

    visible = folder / "visible.txt"
    visible.write_text("hello")
    (folder / ".hidden").write_text("secret")

    visible_stat = stat_entry(visible)
    assert visible_stat is not None
    expected = fingerprint_entries([visible_stat])

    assert folder_fingerprint(folder) == expected