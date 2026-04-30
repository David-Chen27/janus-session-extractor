"""
Tests for extractor.cli
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

SESSION_ID = "5403822363464006"
HANDLE_ID = "7654321098765432"
WSS_PTR = "WSS-0x7c01a800ff50"

_TS_LINE = "[Wed Apr  1 10:52:36 2026] "


def _make_raw_line(content: str) -> str:
    return f"{_TS_LINE}{content}\n"


def _make_match(content: str) -> tuple[str, str]:
    return (_make_raw_line(content), "10:52:36")


# ---------------------------------------------------------------------------
# --list-filters
# ---------------------------------------------------------------------------

class TestListFilters:
    def test_list_filters_prints_and_exits_0(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--list-filters"])
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        # Check all group names appear in stdout
        for group in ("session", "handle", "keepalive", "webrtc", "disconnect", "rtcp", "all"):
            assert group in captured.out

    def test_list_filters_includes_event_types(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--list-filters"])
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        for event_type in ("SESSION_CREATED", "HANDLE_CREATED", "KEEPALIVE", "PUBLISH", "WEBRTC_UP"):
            assert event_type in captured.out

    def test_list_filters_does_not_require_session(self, capsys):
        from extractor.cli import main
        # Should not raise about missing --session
        with pytest.raises(SystemExit) as exc_info:
            main(["--list-filters"])
        assert exc_info.value.code == 0


# ---------------------------------------------------------------------------
# --session validation
# ---------------------------------------------------------------------------

class TestSessionValidation:
    def test_invalid_session_id_too_short(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", "123"])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert 'Error: invalid session ID "123"' in captured.err

    def test_invalid_session_id_non_numeric(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", "abcdefghijklmnop"])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Error: invalid session ID" in captured.err

    def test_invalid_session_id_too_long(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", "1" * 21])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Error: invalid session ID" in captured.err

    def test_valid_session_id_10_digits(self, tmp_path, capsys):
        from extractor.cli import main
        # 10-digit session: valid format, but logs dir won't exist → FileNotFoundError
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", "1234567890", "--logs", str(tmp_path / "nonexistent")])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        # Should fail on missing logs dir, NOT on session validation
        assert "invalid session ID" not in captured.err

    def test_valid_session_id_20_digits(self, tmp_path, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", "1" * 20, "--logs", str(tmp_path / "nonexistent")])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "invalid session ID" not in captured.err

    def test_missing_session_exits_1(self, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main([])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "--session is required" in captured.err


# ---------------------------------------------------------------------------
# --filter validation
# ---------------------------------------------------------------------------

class TestFilterValidation:
    def test_unknown_filter_exits_1(self, tmp_path, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", SESSION_ID, "--filter", "bogusfilter",
                  "--logs", str(tmp_path)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert 'unknown filter "bogusfilter"' in captured.err

    def test_unknown_filter_message_includes_valid_filters(self, tmp_path, capsys):
        from extractor.cli import main
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", SESSION_ID, "--filter", "bogus",
                  "--logs", str(tmp_path)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "session" in captured.err
        assert "webrtc" in captured.err

    def test_valid_filter_does_not_raise_validation(self, tmp_path, capsys):
        from extractor.cli import main
        # Valid filter, but logs dir is empty → no matches or FileNotFoundError
        (tmp_path).mkdir(exist_ok=True)  # ensure dir exists but is empty
        with patch("extractor.cli.discover_files", return_value=[]):
            with patch("extractor.cli.scan", return_value=([], set(), set())):
                with pytest.raises(SystemExit) as exc_info:
                    main(["--session", SESSION_ID, "--filter", "session",
                          "--logs", str(tmp_path)])
        # Should exit 1 because no matches, not because of bad filter
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "unknown filter" not in captured.err


# ---------------------------------------------------------------------------
# FileNotFoundError for --logs
# ---------------------------------------------------------------------------

class TestLogsDirectoryError:
    def test_nonexistent_logs_dir_exits_1(self, tmp_path, capsys):
        from extractor.cli import main
        nonexistent = tmp_path / "no_such_dir"
        with pytest.raises(SystemExit) as exc_info:
            main(["--session", SESSION_ID, "--logs", str(nonexistent)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "Error:" in captured.err


# ---------------------------------------------------------------------------
# 0 matches → exit 1
# ---------------------------------------------------------------------------

class TestNoMatches:
    def test_zero_matches_exits_1(self, tmp_path, capsys):
        from extractor.cli import main
        with patch("extractor.cli.discover_files", return_value=[]):
            with patch("extractor.cli.scan", return_value=([], set(), set())):
                with pytest.raises(SystemExit) as exc_info:
                    main(["--session", SESSION_ID, "--logs", str(tmp_path)])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert f"No matches found for session {SESSION_ID}" in captured.err

    def test_zero_matches_does_not_create_output_files(self, tmp_path, monkeypatch, capsys):
        from extractor.cli import main
        monkeypatch.chdir(tmp_path)
        with patch("extractor.cli.discover_files", return_value=[]):
            with patch("extractor.cli.scan", return_value=([], set(), set())):
                with pytest.raises(SystemExit):
                    main(["--session", SESSION_ID, "--logs", str(tmp_path)])
        # output directory should not exist or should be empty
        output_dir = tmp_path / "output"
        if output_dir.exists():
            assert list(output_dir.iterdir()) == []


# ---------------------------------------------------------------------------
# Output modes
# ---------------------------------------------------------------------------

def _fake_scan_result():
    """Return a plausible scan result with one match."""
    raw_line = _make_raw_line(f"Creating new session: {SESSION_ID}")
    return ([(raw_line, "10:52:36")], {HANDLE_ID}, {WSS_PTR})


class TestOutputModes:
    def _run_main(self, tmp_path, monkeypatch, extra_args=None):
        """Helper: run main() with mocked I/O in a temp directory."""
        from extractor.cli import main
        monkeypatch.chdir(tmp_path)
        args = ["--session", SESSION_ID, "--logs", str(tmp_path)]
        if extra_args:
            args += extra_args
        with patch("extractor.cli.discover_files", return_value=[]):
            with patch("extractor.cli.scan", return_value=_fake_scan_result()):
                main(args)

    def test_output_both_creates_raw_and_summary(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch)
        raw_file = tmp_path / "output" / f"{SESSION_ID}_raw.log"
        summary_file = tmp_path / "output" / f"{SESSION_ID}_summary.txt"
        assert raw_file.exists(), "raw log file should be created"
        assert summary_file.exists(), "summary file should be created"

    def test_output_both_prints_summary_to_stdout(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch)
        captured = capsys.readouterr()
        assert SESSION_ID in captured.out

    def test_output_raw_creates_only_raw(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch, extra_args=["--output", "raw"])
        raw_file = tmp_path / "output" / f"{SESSION_ID}_raw.log"
        summary_file = tmp_path / "output" / f"{SESSION_ID}_summary.txt"
        assert raw_file.exists(), "raw log file should be created"
        assert not summary_file.exists(), "summary file should NOT be created"

    def test_output_raw_does_not_print_summary(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch, extra_args=["--output", "raw"])
        captured = capsys.readouterr()
        # stdout should be empty (summary not printed)
        assert captured.out.strip() == ""

    def test_output_summary_creates_only_summary(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch, extra_args=["--output", "summary"])
        raw_file = tmp_path / "output" / f"{SESSION_ID}_raw.log"
        summary_file = tmp_path / "output" / f"{SESSION_ID}_summary.txt"
        assert not raw_file.exists(), "raw log file should NOT be created"
        assert summary_file.exists(), "summary file should be created"

    def test_output_summary_prints_to_stdout(self, tmp_path, monkeypatch, capsys):
        self._run_main(tmp_path, monkeypatch, extra_args=["--output", "summary"])
        captured = capsys.readouterr()
        assert SESSION_ID in captured.out

    def test_raw_file_content_matches_format_raw(self, tmp_path, monkeypatch, capsys):
        from extractor.formatter import format_raw
        self._run_main(tmp_path, monkeypatch, extra_args=["--output", "raw"])
        raw_file = tmp_path / "output" / f"{SESSION_ID}_raw.log"
        content = raw_file.read_text(encoding="utf-8")
        assert SESSION_ID in content


# ---------------------------------------------------------------------------
# --filter filtering
# ---------------------------------------------------------------------------

class TestFilterBehavior:
    def _run_with_filter(self, tmp_path, monkeypatch, filter_arg, scan_result):
        from extractor.cli import main
        monkeypatch.chdir(tmp_path)
        args = [
            "--session", SESSION_ID,
            "--logs", str(tmp_path),
            "--filter", filter_arg,
            "--output", "summary",
        ]
        with patch("extractor.cli.discover_files", return_value=[]):
            with patch("extractor.cli.scan", return_value=scan_result):
                try:
                    main(args)
                except SystemExit as e:
                    return e.code
        return 0

    def test_filter_session_keeps_session_events(self, tmp_path, monkeypatch, capsys):
        raw = _make_raw_line(f"Creating new session: {SESSION_ID}")
        matches = [(raw, "10:52:36")]
        scan_result = (matches, {HANDLE_ID}, set())
        code = self._run_with_filter(tmp_path, monkeypatch, "session", scan_result)
        assert code == 0
        captured = capsys.readouterr()
        assert "SESSION_CREATED" in captured.out

    def test_filter_removes_non_matching_events(self, tmp_path, monkeypatch, capsys):
        # Only keepalive lines; filter=session should discard them → no matches → exit 1
        raw = _make_raw_line(f"Got a keep-alive for session {SESSION_ID}")
        matches = [(raw, "10:52:36")]
        scan_result = (matches, {HANDLE_ID}, set())
        code = self._run_with_filter(tmp_path, monkeypatch, "session", scan_result)
        assert code == 1
        captured = capsys.readouterr()
        assert "No matches" in captured.err

    def test_filter_all_keeps_all_events(self, tmp_path, monkeypatch, capsys):
        raw = _make_raw_line(f"Got a keep-alive for session {SESSION_ID}")
        matches = [(raw, "10:52:36")]
        scan_result = (matches, {HANDLE_ID}, set())
        code = self._run_with_filter(tmp_path, monkeypatch, "all", scan_result)
        assert code == 0

    def test_filter_multiple_groups(self, tmp_path, monkeypatch, capsys):
        # session + keepalive: both SESSION_CREATED and KEEPALIVE events should pass
        raw1 = _make_raw_line(f"Creating new session: {SESSION_ID}")
        raw2 = _make_raw_line(f"Got a keep-alive for session {SESSION_ID}")
        matches = [(raw1, "10:52:36"), (raw2, "10:53:00")]
        scan_result = (matches, {HANDLE_ID}, set())
        code = self._run_with_filter(tmp_path, monkeypatch, "session,keepalive", scan_result)
        assert code == 0
        captured = capsys.readouterr()
        assert "SESSION_CREATED" in captured.out
        assert "KEEPALIVE" in captured.out


# ---------------------------------------------------------------------------
# Progress output format
# ---------------------------------------------------------------------------

class TestProgressOutput:
    def test_progress_written_to_stderr(self, tmp_path, monkeypatch, capsys):
        from extractor.cli import main
        monkeypatch.chdir(tmp_path)

        # We need scan to actually call the progress_callback.
        def fake_scan(session_id, files, progress_callback=None):
            if progress_callback and files:
                progress_callback("janus.log", 1, 1)
                progress_callback("janus.log", 1, 1)  # simulate 2nd pass
            raw = _make_raw_line(f"Creating new session: {SESSION_ID}")
            return ([(raw, "10:52:36")], {HANDLE_ID}, set())

        fake_files = [Path(tmp_path / "janus.log")]
        fake_files[0].write_text("x", encoding="utf-8")

        with patch("extractor.cli.discover_files", return_value=fake_files):
            with patch("extractor.cli.scan", side_effect=fake_scan):
                main(["--session", SESSION_ID, "--logs", str(tmp_path),
                      "--output", "raw"])

        captured = capsys.readouterr()
        # Progress lines should be in stderr
        assert "Pass" in captured.err
        assert "janus.log" in captured.err
