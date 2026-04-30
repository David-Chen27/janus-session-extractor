"""
Unit tests for extractor.log_reader.read_lines.
"""

import gzip
import sys
from pathlib import Path

import pytest

# Allow importing from the extractor package without an __init__.py
sys.path.insert(0, str(Path(__file__).parent.parent))

from extractor.log_reader import read_lines


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return p


def _write_gz(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(content)
    return p


# ---------------------------------------------------------------------------
# Plain text tests
# ---------------------------------------------------------------------------

class TestPlainText:
    def test_single_timestamped_line(self, tmp_path):
        content = "[Thu Apr 30 10:52:36 2026] hello world\n"
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert len(results) == 1
        line, ts = results[0]
        assert line == content
        assert ts == "10:52:36"

    def test_multiple_timestamped_lines(self, tmp_path):
        content = (
            "[Thu Apr 30 10:52:36 2026] first\n"
            "[Thu Apr 30 11:00:00 2026] second\n"
        )
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert results[0][1] == "10:52:36"
        assert results[1][1] == "11:00:00"

    def test_carry_forward_continuation_line(self, tmp_path):
        content = (
            "[Thu Apr 30 10:52:36 2026] header line\n"
            "    continuation line\n"
            "another continuation\n"
        )
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert results[0][1] == "10:52:36"
        assert results[1][1] == "10:52:36"  # carried forward
        assert results[2][1] == "10:52:36"  # still carried forward

    def test_initial_timestamp_is_empty(self, tmp_path):
        content = "no timestamp here\n"
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert results[0][1] == ""

    def test_mixed_timestamped_and_continuation(self, tmp_path):
        content = (
            "preamble line\n"
            "[Thu Apr 30 09:00:00 2026] block A\n"
            "  continuation of A\n"
            "[Thu Apr 30 09:01:00 2026] block B\n"
            "  continuation of B\n"
        )
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert results[0][1] == ""           # preamble – no ts yet
        assert results[1][1] == "09:00:00"   # block A header
        assert results[2][1] == "09:00:00"   # continuation A
        assert results[3][1] == "09:01:00"   # block B header
        assert results[4][1] == "09:01:00"   # continuation B

    def test_single_digit_day_with_padding(self, tmp_path):
        """Day "  1" (space-padded) should still parse correctly."""
        content = "[Thu Apr  1 08:00:00 2026] padded day\n"
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(p))
        assert results[0][1] == "08:00:00"

    def test_raw_line_preserved(self, tmp_path):
        content = "[Thu Apr 30 10:52:36 2026] keep me intact\n"
        p = _write(tmp_path, "test.log", content)
        line, _ = list(read_lines(p))[0]
        assert line == content

    def test_empty_file(self, tmp_path):
        p = _write(tmp_path, "empty.log", "")
        assert list(read_lines(p)) == []

    def test_accepts_string_path(self, tmp_path):
        content = "[Thu Apr 30 10:00:00 2026] string path\n"
        p = _write(tmp_path, "test.log", content)
        results = list(read_lines(str(p)))  # pass str, not Path
        assert results[0][1] == "10:00:00"


# ---------------------------------------------------------------------------
# Gzip tests
# ---------------------------------------------------------------------------

class TestGzip:
    def test_basic_gz_read(self, tmp_path):
        content = "[Thu Apr 30 10:52:36 2026] gz line\n"
        p = _write_gz(tmp_path, "test.log.gz", content)
        results = list(read_lines(p))
        assert len(results) == 1
        assert results[0][1] == "10:52:36"

    def test_gz_carry_forward(self, tmp_path):
        content = (
            "[Thu Apr 30 12:00:00 2026] gz header\n"
            "continuation in gz\n"
        )
        p = _write_gz(tmp_path, "test.log.gz", content)
        results = list(read_lines(p))
        assert results[0][1] == "12:00:00"
        assert results[1][1] == "12:00:00"

    def test_gz_raw_line_preserved(self, tmp_path):
        content = "[Thu Apr 30 10:52:36 2026] preserved\n"
        p = _write_gz(tmp_path, "test.log.gz", content)
        line, _ = list(read_lines(p))[0]
        assert line == content


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

class TestErrors:
    def test_file_not_found(self, tmp_path):
        missing = tmp_path / "nonexistent.log"
        with pytest.raises(FileNotFoundError):
            list(read_lines(missing))

    def test_gz_file_not_found(self, tmp_path):
        missing = tmp_path / "nonexistent.log.gz"
        with pytest.raises(FileNotFoundError):
            list(read_lines(missing))
