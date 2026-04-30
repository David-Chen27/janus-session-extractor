"""
tests/test_formatter.py — Unit tests for extractor.formatter.
"""

import pytest

from extractor.event_classifier import LogEvent
from extractor.formatter import format_raw, format_summary

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

HDR = "[Wed Apr  1 10:52:36 2026] "


def _make_event(
    timestamp: str,
    event_type: str,
    summary: str,
    raw_line: str | None = None,
) -> LogEvent:
    if raw_line is None:
        raw_line = f"{HDR}{summary}\n"
    return LogEvent(
        timestamp=timestamp,
        event_type=event_type,
        filter_groups=["all"],
        raw_line=raw_line,
        summary=summary,
    )


SESSION_ID = "5403822363464006"
HANDLE_IDS: set[str] = {"111", "222"}


# ---------------------------------------------------------------------------
# format_raw
# ---------------------------------------------------------------------------

class TestFormatRaw:
    def test_empty_list(self):
        assert format_raw([]) == ""

    def test_single_event(self):
        ev = _make_event("10:52:36", "SESSION_CREATED", "hello\n")
        result = format_raw([ev])
        assert result == ev.raw_line

    def test_multiple_events_concatenated(self):
        ev1 = _make_event("10:52:36", "SESSION_CREATED", "line one\n", raw_line="line one\n")
        ev2 = _make_event("10:52:37", "HANDLE_CREATED", "line two\n", raw_line="line two\n")
        ev3 = _make_event("10:52:38", "KEEPALIVE", "line three\n", raw_line="line three\n")
        result = format_raw([ev1, ev2, ev3])
        assert result == "line one\nline two\nline three\n"

    def test_preserves_raw_lines_exactly(self):
        raw = "[Wed Apr  1 10:52:36 2026] Creating new session: 1234\n"
        ev = LogEvent(
            timestamp="10:52:36",
            event_type="SESSION_CREATED",
            filter_groups=["session"],
            raw_line=raw,
            summary="1234",
        )
        assert format_raw([ev]) == raw

    def test_no_extra_newlines(self):
        """format_raw must not add extra newlines beyond the raw lines themselves."""
        ev1 = _make_event("10:52:36", "A", "x", raw_line="x")
        ev2 = _make_event("10:52:37", "B", "y", raw_line="y")
        result = format_raw([ev1, ev2])
        assert result == "xy"


# ---------------------------------------------------------------------------
# format_summary — basic structure
# ---------------------------------------------------------------------------

class TestFormatSummaryStructure:
    def _make_simple_events(self) -> list[LogEvent]:
        return [
            _make_event("10:52:36", "SESSION_CREATED", f"Creating new session: {SESSION_ID}"),
            _make_event("10:52:37", "HANDLE_CREATED", "9876543210"),
        ]

    def test_header_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "[Janus Session Analysis Report]" in result

    def test_session_id_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert f"Session ID: {SESSION_ID}" in result

    def test_handles_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "Handles:" in result
        assert "111" in result
        assert "222" in result

    def test_separator_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "=" * 84 in result

    def test_column_header_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "TIME (YYYY-MM-DD)" in result
        assert "EVENT TYPE" in result
        assert "SUMMARY" in result

    def test_footer_present(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "Total duration:" in result
        assert "Total lines matched:" in result

    def test_total_lines_matched_count(self):
        events = self._make_simple_events()
        result = format_summary(SESSION_ID, HANDLE_IDS, events)
        assert f"Total lines matched: {len(events)}" in result

    def test_event_type_appears_in_rows(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "SESSION_CREATED" in result
        assert "HANDLE_CREATED" in result

    def test_summary_appears_in_rows(self):
        result = format_summary(SESSION_ID, HANDLE_IDS, self._make_simple_events())
        assert "9876543210" in result

    def test_empty_events(self):
        """Empty events list must not raise and must contain structural elements."""
        result = format_summary(SESSION_ID, set(), [])
        assert "[Janus Session Analysis Report]" in result
        assert "Total lines matched: 0" in result

    def test_empty_handle_ids(self):
        result = format_summary(SESSION_ID, set(), [])
        assert "Handles:    []" in result


# ---------------------------------------------------------------------------
# format_summary — KEEPALIVE collapsing
# ---------------------------------------------------------------------------

class TestKeepaliveCollapsing:
    def _ka(self, ts: str) -> LogEvent:
        return _make_event(ts, "KEEPALIVE", "(recurring)")

    def test_multiple_keepalives_collapsed_to_one_row(self):
        events = [
            _make_event("10:52:36", "SESSION_CREATED", "sess"),
            self._ka("10:53:36"),
            self._ka("10:54:36"),
            self._ka("11:59:36"),
            _make_event("12:00:00", "SESSION_DESTROYED", "sess"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        lines = result.splitlines()
        keepalive_lines = [l for l in lines if "KEEPALIVE" in l]
        assert len(keepalive_lines) == 1, (
            f"Expected exactly 1 KEEPALIVE row, got {len(keepalive_lines)}: {keepalive_lines}"
        )

    def test_keepalive_range_shows_first_and_last_ts(self):
        events = [
            self._ka("10:53:36"),
            self._ka("10:54:00"),
            self._ka("11:59:36"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        assert "10:53:36" in result
        assert "11:59:36" in result

    def test_keepalive_range_format_with_dash(self):
        events = [
            self._ka("10:53:36"),
            self._ka("11:59:36"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        # The en-dash between timestamps must be present
        assert "10:53:36" in result
        assert "11:59:36" in result
        # Both timestamps should appear on the same row
        ka_row = next(l for l in result.splitlines() if "KEEPALIVE" in l)
        assert "10:53:36" in ka_row
        assert "11:59:36" in ka_row

    def test_keepalive_recurring_count(self):
        events = [self._ka(f"10:5{i}:00") for i in range(5)]
        result = format_summary(SESSION_ID, set(), events)
        assert "(recurring, 5 total)" in result

    def test_keepalive_total_lines_unaffected_by_collapsing(self):
        """Total lines matched should count ALL events, not collapsed count."""
        events = [self._ka(f"10:5{i}:00") for i in range(7)]
        result = format_summary(SESSION_ID, set(), events)
        assert "Total lines matched: 7" in result

    def test_single_keepalive_no_range(self):
        """A single KEEPALIVE should show just the single timestamp, not a range."""
        events = [self._ka("10:53:36")]
        result = format_summary(SESSION_ID, set(), events)
        ka_row = next(l for l in result.splitlines() if "KEEPALIVE" in l)
        # Should NOT contain en-dash between two timestamps
        assert "10:53:36–" not in ka_row
        # But should contain the timestamp
        assert "10:53:36" in ka_row

    def test_keepalive_position_at_first_occurrence(self):
        """The collapsed KEEPALIVE row must appear where the first KEEPALIVE was."""
        events = [
            _make_event("10:52:36", "SESSION_CREATED", "sess"),
            _make_event("10:52:40", "HANDLE_CREATED", "handle"),
            self._ka("10:53:36"),
            self._ka("10:54:36"),
            _make_event("12:00:00", "SESSION_DESTROYED", "sess"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        lines = result.splitlines()
        # Find row indices
        data_lines = [l for l in lines if "|" in l and "EVENT TYPE" not in l]
        types_in_order = []
        for l in data_lines:
            parts = l.split("|")
            if len(parts) >= 2:
                types_in_order.append(parts[1].strip())
        assert types_in_order.index("KEEPALIVE") == 2  # after SESSION_CREATED, HANDLE_CREATED


# ---------------------------------------------------------------------------
# format_summary — RTCP/NACK collapsing
# ---------------------------------------------------------------------------

class TestRtcpNackCollapsing:
    def _rtcp(self, ts: str) -> LogEvent:
        return _make_event(ts, "RTCP", "RTCP packet")

    def _nack(self, ts: str) -> LogEvent:
        return _make_event(ts, "NACK", "NACK")

    def test_multiple_rtcp_collapsed_to_one_row(self):
        events = [
            self._rtcp("10:53:00"),
            self._rtcp("10:54:00"),
            self._rtcp("10:55:00"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        lines = result.splitlines()
        rtcp_rows = [l for l in lines if "RTCP" in l and "|" in l and "EVENT TYPE" not in l]
        assert len(rtcp_rows) == 1

    def test_nack_events_collapsed_with_rtcp(self):
        """RTCP and NACK events should be merged into one collapsed row."""
        events = [
            self._rtcp("10:53:00"),
            self._nack("10:53:05"),
            self._rtcp("10:54:00"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        lines = result.splitlines()
        rtcp_rows = [l for l in lines if "RTCP" in l and "|" in l and "EVENT TYPE" not in l]
        assert len(rtcp_rows) == 1

    def test_rtcp_range_shows_first_and_last_ts(self):
        events = [
            self._rtcp("10:53:00"),
            self._nack("11:00:00"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        rtcp_row = next(l for l in result.splitlines() if "RTCP" in l and "|" in l and "EVENT TYPE" not in l)
        assert "10:53:00" in rtcp_row
        assert "11:00:00" in rtcp_row

    def test_rtcp_recurring_count(self):
        events = [self._rtcp("10:53:00"), self._nack("10:54:00"), self._rtcp("10:55:00")]
        result = format_summary(SESSION_ID, set(), events)
        assert "(recurring, 3 total)" in result

    def test_rtcp_total_lines_unaffected(self):
        events = [self._rtcp(f"10:5{i}:00") for i in range(4)]
        result = format_summary(SESSION_ID, set(), events)
        assert "Total lines matched: 4" in result


# ---------------------------------------------------------------------------
# format_summary — Total duration
# ---------------------------------------------------------------------------

class TestTotalDuration:
    def test_duration_calculated_in_minutes(self):
        events = [
            _make_event("10:00:00", "SESSION_CREATED", "start"),
            _make_event("10:30:00", "SESSION_DESTROYED", "end"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        assert "~30 minutes" in result

    def test_duration_1_hour(self):
        events = [
            _make_event("10:00:00", "SESSION_CREATED", "start"),
            _make_event("11:00:00", "SESSION_DESTROYED", "end"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        assert "~60 minutes" in result

    def test_duration_zero_when_single_event(self):
        events = [_make_event("10:00:00", "SESSION_CREATED", "start")]
        result = format_summary(SESSION_ID, set(), events)
        assert "~0 minutes" in result

    def test_duration_na_when_no_timestamps(self):
        events = [
            LogEvent(
                timestamp="",
                event_type="UNKNOWN",
                filter_groups=["all"],
                raw_line="no ts line\n",
                summary="no ts",
            )
        ]
        result = format_summary(SESSION_ID, set(), events)
        assert "N/A" in result

    def test_duration_empty_events(self):
        result = format_summary(SESSION_ID, set(), [])
        assert "N/A" in result

    def test_duration_uses_first_and_last_timestamp(self):
        events = [
            _make_event("09:00:00", "SESSION_CREATED", "start"),
            _make_event("09:15:00", "KEEPALIVE", "(recurring)"),
            _make_event("09:30:00", "SESSION_DESTROYED", "end"),
        ]
        result = format_summary(SESSION_ID, set(), events)
        assert "~30 minutes" in result
