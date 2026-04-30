"""
Tests for extractor.file_discovery.discover_files
"""

import pytest
from pathlib import Path

from extractor.file_discovery import discover_files


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _touch(path: Path) -> Path:
    """Create an empty regular file and return its path."""
    path.touch()
    return path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDiscoverFiles:

    def test_empty_directory_returns_empty_list(self, tmp_path):
        result = discover_files(tmp_path)
        assert result == []

    def test_nonexistent_directory_raises_file_not_found(self, tmp_path):
        missing = tmp_path / "no_such_dir"
        with pytest.raises(FileNotFoundError):
            discover_files(missing)

    def test_error_message_contains_path(self, tmp_path):
        missing = tmp_path / "no_such_dir"
        with pytest.raises(FileNotFoundError, match=str(missing)):
            discover_files(missing)

    def test_active_log_only(self, tmp_path):
        active = _touch(tmp_path / "janus.log")
        result = discover_files(tmp_path)
        assert result == [active]

    def test_single_rotated_gz(self, tmp_path):
        f = _touch(tmp_path / "janus.log-202401010000.gz")
        result = discover_files(tmp_path)
        assert result == [f]

    def test_single_rotated_plain(self, tmp_path):
        f = _touch(tmp_path / "janus.log-202401010000")
        result = discover_files(tmp_path)
        assert result == [f]

    def test_active_log_sorted_last(self, tmp_path):
        active = _touch(tmp_path / "janus.log")
        rotated = _touch(tmp_path / "janus.log-202401010000.gz")
        result = discover_files(tmp_path)
        assert result == [rotated, active]

    def test_mixed_rotated_gz_plain_and_active_sorted_correctly(self, tmp_path):
        """
        Files created in reverse order to ensure sorting is not insertion-order.
        Expected chronological order:
          janus.log-202301010000.gz   (oldest)
          janus.log-202306150830      (plain)
          janus.log-202312311200.gz   (newer gz)
          janus.log-202401010000      (plain, newest rotated)
          janus.log                   (active, always last)
        """
        active  = _touch(tmp_path / "janus.log")
        r4      = _touch(tmp_path / "janus.log-202401010000")
        r3      = _touch(tmp_path / "janus.log-202312311200.gz")
        r2      = _touch(tmp_path / "janus.log-202306150830")
        r1      = _touch(tmp_path / "janus.log-202301010000.gz")

        result = discover_files(tmp_path)
        assert result == [r1, r2, r3, r4, active]

    def test_unrecognised_files_are_ignored(self, tmp_path):
        _touch(tmp_path / "janus.log.old")
        _touch(tmp_path / "other.log")
        _touch(tmp_path / "janus.log-abc")           # non-numeric suffix
        _touch(tmp_path / "janus.log-2024010100")    # timestamp too short (10 digits)
        _touch(tmp_path / "janus.log-20240101000000")# timestamp too long (14 digits)
        _touch(tmp_path / "README.txt")
        result = discover_files(tmp_path)
        assert result == []

    def test_symlinks_are_ignored(self, tmp_path):
        real = _touch(tmp_path / "janus.log-202401010000.gz")
        link = tmp_path / "janus.log-202312010000.gz"
        link.symlink_to(real)
        result = discover_files(tmp_path)
        # Only the real file should appear
        assert result == [real]

    def test_accepts_string_path(self, tmp_path):
        _touch(tmp_path / "janus.log")
        result = discover_files(str(tmp_path))
        assert len(result) == 1

    def test_returns_path_objects(self, tmp_path):
        _touch(tmp_path / "janus.log")
        result = discover_files(tmp_path)
        assert all(isinstance(p, Path) for p in result)

    def test_multiple_rotated_no_active(self, tmp_path):
        r1 = _touch(tmp_path / "janus.log-202301010000.gz")
        r2 = _touch(tmp_path / "janus.log-202302010000.gz")
        r3 = _touch(tmp_path / "janus.log-202303010000")
        result = discover_files(tmp_path)
        assert result == [r1, r2, r3]

    def test_mixed_with_unrecognised_files(self, tmp_path):
        active  = _touch(tmp_path / "janus.log")
        rotated = _touch(tmp_path / "janus.log-202401010000.gz")
        _touch(tmp_path / "not_janus.log")
        _touch(tmp_path / "janus.log.1")
        result = discover_files(tmp_path)
        assert result == [rotated, active]

    def test_path_is_file_raises_not_a_directory(self, tmp_path):
        """I-2: passing a regular file instead of a directory raises NotADirectoryError."""
        regular_file = _touch(tmp_path / "janus.log")
        with pytest.raises(NotADirectoryError):
            discover_files(regular_file)

    def test_not_a_directory_error_message_contains_path(self, tmp_path):
        """I-2: the error message should include the offending path."""
        regular_file = _touch(tmp_path / "janus.log")
        with pytest.raises(NotADirectoryError, match=str(regular_file)):
            discover_files(regular_file)

    def test_subdirectory_with_matching_name_is_ignored(self, tmp_path):
        """M-4: a subdirectory whose name matches the rotated pattern must be excluded."""
        # Create a subdirectory that looks like a rotated log file
        subdir = tmp_path / "janus.log-202401010000.gz"
        subdir.mkdir()
        # Also create a real rotated log file so the result is non-trivial
        real_file = _touch(tmp_path / "janus.log-202402010000.gz")
        result = discover_files(tmp_path)
        assert result == [real_file]

    def test_subdirectory_named_active_log_is_ignored(self, tmp_path):
        """M-4: a subdirectory named 'janus.log' must not appear in the result."""
        subdir = tmp_path / "janus.log"
        subdir.mkdir()
        result = discover_files(tmp_path)
        assert result == []
