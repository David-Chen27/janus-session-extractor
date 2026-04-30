"""
Tests for extractor.scanner.scan
"""

from pathlib import Path

import pytest

from extractor.scanner import scan


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SESSION_ID = "5403822363464006"
HANDLE_ID = "7654321098765432"
WSS_PTR = "WSS-0x7c01a800ff50"


def _write_log(path: Path, lines: list[str]) -> Path:
    """Write a plain-text log file with the given lines and return its path."""
    path.write_text("".join(lines), encoding="utf-8")
    return path


def _ts_line(hms: str, content: str) -> str:
    """Return a log line with a realistic timestamp header."""
    return f"[Wed Apr  1 {hms} 2026] {content}\n"


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestScanEmptyFiles:

    def test_empty_files_list_returns_empty_results(self):
        matches, handle_ids, wss_pointers = scan(SESSION_ID, [])
        assert matches == []
        assert handle_ids == set()
        assert wss_pointers == set()


class TestScanPass1HandleIds:

    def test_extracts_handle_id_from_creation_line(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"Creating new handle in session {SESSION_ID}: {HANDLE_ID}; 0xdeadbeef"
                ),
            ],
        )
        _, handle_ids, _ = scan(SESSION_ID, [log])
        assert HANDLE_ID in handle_ids

    def test_does_not_extract_handle_id_from_other_session(self, tmp_path):
        other_session = "9999999999999999"
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"Creating new handle in session {other_session}: {HANDLE_ID}; 0xdeadbeef"
                ),
            ],
        )
        _, handle_ids, _ = scan(SESSION_ID, [log])
        assert HANDLE_ID not in handle_ids
        assert handle_ids == set()

    def test_extracts_multiple_handle_ids(self, tmp_path):
        handle2 = "1111222233334444"
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"Creating new handle in session {SESSION_ID}: {HANDLE_ID}; 0x1"
                ),
                _ts_line(
                    "10:00:01",
                    f"Creating new handle in session {SESSION_ID}: {handle2}; 0x2"
                ),
            ],
        )
        _, handle_ids, _ = scan(SESSION_ID, [log])
        assert handle_ids == {HANDLE_ID, handle2}

    def test_no_handle_creation_lines_yields_empty_set(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", f"Some unrelated line with {SESSION_ID}"),
            ],
        )
        _, handle_ids, _ = scan(SESSION_ID, [log])
        assert handle_ids == set()


class TestScanPass1WssPointers:

    def test_extracts_wss_pointer_from_got_session_line(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"[{WSS_PTR}] Got session: {SESSION_ID}"
                ),
            ],
        )
        _, _, wss_pointers = scan(SESSION_ID, [log])
        assert WSS_PTR in wss_pointers

    def test_does_not_extract_wss_pointer_from_other_session_line(self, tmp_path):
        other_session = "9999999999999999"
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"[{WSS_PTR}] Got session: {other_session}"
                ),
            ],
        )
        _, _, wss_pointers = scan(SESSION_ID, [log])
        assert wss_pointers == set()

    def test_extracts_multiple_wss_pointers(self, tmp_path):
        wss2 = "WSS-0xaabbccdd1122"
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", f"[{WSS_PTR}] Got session: {SESSION_ID}"),
                _ts_line("10:00:01", f"[{wss2}] Got session: {SESSION_ID}"),
            ],
        )
        _, _, wss_pointers = scan(SESSION_ID, [log])
        assert wss_pointers == {WSS_PTR, wss2}

    def test_no_wss_pointer_lines_yields_empty_set(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", f"No wss pointer here: {SESSION_ID}"),
            ],
        )
        _, _, wss_pointers = scan(SESSION_ID, [log])
        assert wss_pointers == set()

    def test_extracts_wss_pointer_with_uppercase_hex(self, tmp_path):
        # C printf may output uppercase hex, e.g. 0x7C01A800FF50
        wss_uppercase = "WSS-0x7C01A800FF50"
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"[{wss_uppercase}] Got session: {SESSION_ID}"
                ),
            ],
        )
        _, _, wss_pointers = scan(SESSION_ID, [log])
        assert wss_uppercase in wss_pointers


class TestScanPass2Matches:

    def test_pass2_collects_lines_containing_session_id(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", f"Session created: {SESSION_ID}"),
                _ts_line("10:00:01", "Unrelated line"),
            ],
        )
        matches, _, _ = scan(SESSION_ID, [log])
        assert len(matches) == 1
        assert SESSION_ID in matches[0][0]

    def test_pass2_collects_lines_containing_handle_id(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line(
                    "10:00:00",
                    f"Creating new handle in session {SESSION_ID}: {HANDLE_ID}; 0x1"
                ),
                _ts_line("10:00:01", f"Handle event for {HANDLE_ID}"),
                _ts_line("10:00:02", "Unrelated line"),
            ],
        )
        matches, _, _ = scan(SESSION_ID, [log])
        lines = [m[0] for m in matches]
        # The creation line (contains session_id) and the handle event line (contains handle_id)
        assert any(HANDLE_ID in line for line in lines)
        # Unrelated line should not appear
        assert not any("Unrelated line" in line for line in lines)

    def test_pass2_collects_lines_containing_wss_pointer(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", f"[{WSS_PTR}] Got session: {SESSION_ID}"),
                _ts_line("10:00:01", f"[{WSS_PTR}] Sending message"),
                _ts_line("10:00:02", "Unrelated line"),
            ],
        )
        matches, _, _ = scan(SESSION_ID, [log])
        lines = [m[0] for m in matches]
        assert any(WSS_PTR in line for line in lines)
        assert not any("Unrelated line" in line for line in lines)

    def test_pass2_preserves_timestamp(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("12:34:56", f"Session event {SESSION_ID}"),
            ],
        )
        matches, _, _ = scan(SESSION_ID, [log])
        assert len(matches) == 1
        assert matches[0][1] == "12:34:56"

    def test_pass2_preserves_order_across_files(self, tmp_path):
        log1 = _write_log(
            tmp_path / "janus.log-202401010000",
            [_ts_line("10:00:00", f"First file session {SESSION_ID}")],
        )
        log2 = _write_log(
            tmp_path / "janus.log",
            [_ts_line("11:00:00", f"Second file session {SESSION_ID}")],
        )
        matches, _, _ = scan(SESSION_ID, [log1, log2])
        assert len(matches) == 2
        assert "First file" in matches[0][0]
        assert "Second file" in matches[1][0]

    def test_unrelated_lines_are_excluded(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [
                _ts_line("10:00:00", "Nothing relevant here"),
                _ts_line("10:00:01", "Another unrelated line"),
            ],
        )
        matches, _, _ = scan(SESSION_ID, [log])
        assert matches == []


class TestScanProgressCallback:

    def test_progress_callback_called_for_each_file_per_pass(self, tmp_path):
        log1 = _write_log(
            tmp_path / "janus.log-202401010000",
            [_ts_line("10:00:00", f"event {SESSION_ID}")],
        )
        log2 = _write_log(
            tmp_path / "janus.log",
            [_ts_line("11:00:00", f"event {SESSION_ID}")],
        )
        calls: list[tuple[str, int, int]] = []

        def callback(filename: str, current: int, total: int) -> None:
            calls.append((filename, current, total))

        scan(SESSION_ID, [log1, log2], progress_callback=callback)

        # 2 files × 2 passes = 4 calls
        assert len(calls) == 4

    def test_progress_callback_receives_correct_totals(self, tmp_path):
        logs = []
        for i in range(3):
            log = _write_log(
                tmp_path / f"janus.log-20240101000{i}",
                [_ts_line("10:00:00", f"event {SESSION_ID}")],
            )
            logs.append(log)

        calls: list[tuple[str, int, int]] = []

        def callback(filename: str, current: int, total: int) -> None:
            calls.append((filename, current, total))

        scan(SESSION_ID, logs, progress_callback=callback)

        # Every call should report total == 3
        assert all(c[2] == 3 for c in calls)
        # current values per pass should be 1, 2, 3
        pass1_currents = [c[1] for c in calls[:3]]
        assert pass1_currents == [1, 2, 3]

    def test_no_progress_callback_does_not_raise(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [_ts_line("10:00:00", f"event {SESSION_ID}")],
        )
        # Should not raise even without a callback
        matches, _, _ = scan(SESSION_ID, [log], progress_callback=None)
        assert len(matches) == 1

    def test_progress_callback_receives_filename_not_full_path(self, tmp_path):
        log = _write_log(
            tmp_path / "janus.log",
            [_ts_line("10:00:00", f"event {SESSION_ID}")],
        )
        filenames: list[str] = []

        def callback(filename: str, current: int, total: int) -> None:
            filenames.append(filename)

        scan(SESSION_ID, [log], progress_callback=callback)
        assert all(filename == "janus.log" for filename in filenames)
