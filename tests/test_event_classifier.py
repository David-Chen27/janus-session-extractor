"""
tests/test_event_classifier.py — Unit tests for extractor.event_classifier.

Each test uses realistic Janus log lines (with the standard timestamp header).
"""

import pytest

from extractor.event_classifier import LogEvent, classify

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
TS = "10:52:36"
HDR = "[Wed Apr  1 10:52:36 2026] "


def _line(body: str) -> str:
    return HDR + body


# ---------------------------------------------------------------------------
# SESSION_CREATED
# ---------------------------------------------------------------------------
class TestSessionCreated:
    def test_classification(self):
        line = _line("Creating new session: 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "SESSION_CREATED"

    def test_filter_groups(self):
        line = _line("Creating new session: 1234567890")
        ev = classify(line, TS)
        assert ev.filter_groups == ["session"]

    def test_summary_extracts_session_id(self):
        line = _line("Creating new session: 1234567890")
        ev = classify(line, TS)
        assert ev.summary == "1234567890"

    def test_timestamp_preserved(self):
        line = _line("Creating new session: 999")
        ev = classify(line, TS)
        assert ev.timestamp == TS

    def test_raw_line_preserved(self):
        line = _line("Creating new session: 999")
        ev = classify(line, TS)
        assert ev.raw_line == line


# ---------------------------------------------------------------------------
# SESSION_DESTROYED
# ---------------------------------------------------------------------------
class TestSessionDestroyed:
    def test_classification(self):
        line = _line("Destroying session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "SESSION_DESTROYED"

    def test_filter_groups(self):
        line = _line("Destroying session 1234567890")
        ev = classify(line, TS)
        assert ev.filter_groups == ["session"]

    def test_summary_extracts_session_id(self):
        line = _line("Destroying session 1234567890")
        ev = classify(line, TS)
        assert ev.summary == "1234567890"


# ---------------------------------------------------------------------------
# HANDLE_CREATED
# ---------------------------------------------------------------------------
class TestHandleCreated:
    def test_classification(self):
        line = _line("Creating new handle in session 1234567890: 9876543210; 0xdeadbeef")
        ev = classify(line, TS)
        assert ev.event_type == "HANDLE_CREATED"

    def test_filter_groups(self):
        line = _line("Creating new handle in session 1234567890: 9876543210; 0xdeadbeef")
        ev = classify(line, TS)
        assert ev.filter_groups == ["handle"]

    def test_summary_strips_hex_suffix(self):
        line = _line("Creating new handle in session 1234567890: 9876543210; 0xdeadbeef")
        ev = classify(line, TS)
        assert ev.summary == "9876543210"

    def test_summary_without_hex_suffix(self):
        line = _line("Creating new handle in session 1234567890: 9876543210")
        ev = classify(line, TS)
        assert ev.summary == "9876543210"


# ---------------------------------------------------------------------------
# HANDLE_DETACH
# ---------------------------------------------------------------------------
class TestHandleDetach:
    def test_first_keyword(self):
        line = _line("Handle detached in session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "HANDLE_DETACH"
        assert ev.filter_groups == ["handle"]
        assert ev.summary == "Handle detached"

    def test_second_keyword(self):
        line = _line("Telling the plugin about the handle detach for handle 9876543210")
        ev = classify(line, TS)
        assert ev.event_type == "HANDLE_DETACH"
        assert ev.summary == "Handle detached"


# ---------------------------------------------------------------------------
# RESOURCE_CLEANUP
# ---------------------------------------------------------------------------
class TestResourceCleanup:
    def test_first_keyword(self):
        line = _line("Handle and related resources freed in session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "RESOURCE_CLEANUP"

    def test_second_keyword(self):
        line = _line("Handle thread ended for handle 9876543210")
        ev = classify(line, TS)
        assert ev.event_type == "RESOURCE_CLEANUP"

    def test_filter_groups_multi(self):
        """RESOURCE_CLEANUP must have both 'handle' and 'disconnect'."""
        line = _line("Handle and related resources freed in session 1234567890")
        ev = classify(line, TS)
        assert ev.filter_groups == ["handle", "disconnect"]

    def test_summary(self):
        line = _line("Handle and related resources freed in session 1234567890")
        ev = classify(line, TS)
        assert ev.summary == "Resources freed"


# ---------------------------------------------------------------------------
# KEEPALIVE
# ---------------------------------------------------------------------------
class TestKeepalive:
    def test_lowercase_keyword(self):
        line = _line("Got a keepalive on session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "KEEPALIVE"
        assert ev.filter_groups == ["keepalive"]
        assert ev.summary == "(recurring)"

    def test_got_keep_alive_keyword(self):
        line = _line("Got a keep-alive on session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "KEEPALIVE"
        assert ev.summary == "(recurring)"


# ---------------------------------------------------------------------------
# JOIN
# ---------------------------------------------------------------------------
class TestJoin:
    _VALID_JSON = '{"janus":"message","body":{"request":"join","room":1234,"display":"Alice"}}'

    def test_classification(self):
        line = _line(self._VALID_JSON)
        ev = classify(line, TS)
        assert ev.event_type == "JOIN"
        assert ev.filter_groups == ["session"]

    def test_summary_json_parsed(self):
        line = _line(self._VALID_JSON)
        ev = classify(line, TS)
        assert ev.summary == "room: 1234, display: Alice"

    def test_summary_fallback_on_bad_json(self):
        line = _line('"request":"join" not-valid-json')
        ev = classify(line, TS)
        assert ev.event_type == "JOIN"
        # fallback: first 80 chars of raw_line
        assert ev.summary == line[:80]

    def test_summary_fallback_missing_body_keys(self):
        # Valid JSON but missing 'room'/'display' in body
        line = _line('{"body":{"request":"join"}}')
        ev = classify(line, TS)
        assert ev.event_type == "JOIN"
        assert ev.summary == line[:80]


# ---------------------------------------------------------------------------
# PUBLISH
# ---------------------------------------------------------------------------
class TestPublish:
    _VALID_JSON = '{"janus":"message","body":{"request":"publish","audio":true,"video":true}}'

    def test_classification(self):
        line = _line(self._VALID_JSON)
        ev = classify(line, TS)
        assert ev.event_type == "PUBLISH"
        assert ev.filter_groups == ["webrtc"]

    def test_summary_json_parsed(self):
        line = _line(self._VALID_JSON)
        ev = classify(line, TS)
        assert ev.summary == "audio: True, video: True"

    def test_summary_fallback_on_bad_json(self):
        line = _line('"request":"publish" not-valid-json')
        ev = classify(line, TS)
        assert ev.event_type == "PUBLISH"
        assert ev.summary == line[:80]


# ---------------------------------------------------------------------------
# Trailing-text JSON parsing (regression: _first_json_object with extra text)
# ---------------------------------------------------------------------------
class TestTrailingTextJson:
    """JSON embedded in a line that has extra text after the closing brace."""

    def test_join_with_trailing_text(self):
        """JOIN line: JSON followed by extra text must still be parsed correctly."""
        json_part = '{"janus":"message","body":{"request":"join","room":42,"display":"Bob"}}'
        line = _line(json_part + " extra trailing text ignored")
        ev = classify(line, TS)
        assert ev.event_type == "JOIN"
        assert ev.summary == "room: 42, display: Bob"

    def test_publish_with_trailing_text(self):
        """PUBLISH line: JSON followed by extra text must still be parsed correctly."""
        json_part = '{"janus":"message","body":{"request":"publish","audio":true,"video":false}}'
        line = _line(json_part + " some extra suffix")
        ev = classify(line, TS)
        assert ev.event_type == "PUBLISH"
        assert ev.summary == "audio: True, video: False"


# ---------------------------------------------------------------------------
# HANDLE_CREATED fallback without ": " must not include timestamp
# ---------------------------------------------------------------------------
class TestHandleCreatedFallback:
    def test_fallback_strips_timestamp(self):
        """When no ': ' separator exists, fallback must not start with the log header."""
        # Craft a line where rfind(": ") returns -1 — use a body with no ": " at all
        body = "Creating new handle in session no-colon-sep-here"
        line = _line(body)
        ev = classify(line, TS)
        assert ev.event_type == "HANDLE_CREATED"
        # Summary must NOT contain the bracketed timestamp header
        assert not ev.summary.startswith("[")
        # Summary should start with content after the header
        assert ev.summary.startswith("Creating")


# ---------------------------------------------------------------------------
# WEBRTC_UP
# ---------------------------------------------------------------------------
class TestWebrtcUp:
    def test_classification(self):
        line = _line("webrtcup event for session 1234567890")
        ev = classify(line, TS)
        assert ev.event_type == "WEBRTC_UP"
        assert ev.filter_groups == ["webrtc"]
        assert ev.summary == "WebRTC up"


# ---------------------------------------------------------------------------
# ICE_STATE
# ---------------------------------------------------------------------------
class TestIceState:
    def test_classification(self):
        line = _line("WebRTC resources freed for handle 9876543210")
        ev = classify(line, TS)
        assert ev.event_type == "ICE_STATE"

    def test_filter_groups_multi(self):
        """ICE_STATE must have both 'webrtc' and 'disconnect'."""
        line = _line("WebRTC resources freed for handle 9876543210")
        ev = classify(line, TS)
        assert ev.filter_groups == ["webrtc", "disconnect"]

    def test_summary(self):
        line = _line("WebRTC resources freed for handle 9876543210")
        ev = classify(line, TS)
        assert ev.summary == "WebRTC resources freed"


# ---------------------------------------------------------------------------
# WS_CLOSED
# ---------------------------------------------------------------------------
class TestWsClosed:
    def test_first_keyword(self):
        line = _line("WS connection down for client 192.168.1.1")
        ev = classify(line, TS)
        assert ev.event_type == "WS_CLOSED"
        assert ev.filter_groups == ["disconnect"]
        assert ev.summary == "WS connection down"

    def test_second_keyword(self):
        line = _line("Destroying WebSocket client 0xdeadbeef")
        ev = classify(line, TS)
        assert ev.event_type == "WS_CLOSED"
        assert ev.summary == "Destroying WebSocket client"


# ---------------------------------------------------------------------------
# RTCP
# ---------------------------------------------------------------------------
class TestRtcp:
    def test_got_video_rtcp(self):
        line = _line("Got video RTCP from handle 9876543210")
        ev = classify(line, TS)
        assert ev.event_type == "RTCP"
        assert ev.filter_groups == ["rtcp"]
        assert ev.summary == "RTCP packet"

    def test_got_an_rtcp_packet(self):
        line = _line("Got an RTCP packet from handle 9876543210")
        ev = classify(line, TS)
        assert ev.event_type == "RTCP"
        assert ev.summary == "RTCP packet"


# ---------------------------------------------------------------------------
# NACK
# ---------------------------------------------------------------------------
class TestNack:
    def test_nack_keyword(self):
        line = _line("NACK received for packet 42")
        ev = classify(line, TS)
        assert ev.event_type == "NACK"
        assert ev.filter_groups == ["rtcp"]
        assert ev.summary == "NACK"

    def test_retransmitted_keyword(self):
        line = _line("Retransmitted packet 42")
        ev = classify(line, TS)
        assert ev.event_type == "NACK"
        assert ev.summary == "Retransmitted"

    def test_cant_retransmit_keyword(self):
        line = _line("Can't retransmit packet 42")
        ev = classify(line, TS)
        assert ev.event_type == "NACK"
        assert ev.summary == "Can't retransmit"


# ---------------------------------------------------------------------------
# UNKNOWN
# ---------------------------------------------------------------------------
class TestUnknown:
    def test_unrecognised_line(self):
        line = _line("Some totally unknown log message here")
        ev = classify(line, TS)
        assert ev.event_type == "UNKNOWN"
        assert ev.filter_groups == ["all"]

    def test_summary_strips_timestamp_prefix(self):
        body = "Some totally unknown log message here"
        line = _line(body)
        ev = classify(line, TS)
        # Summary should not contain the timestamp header prefix
        assert ev.summary.startswith("Some")

    def test_summary_truncated_to_80(self):
        long_body = "x" * 200
        line = _line(long_body)
        ev = classify(line, TS)
        assert len(ev.summary) <= 80

    def test_empty_timestamp(self):
        line = "continuation line with no timestamp"
        ev = classify(line, "")
        assert ev.timestamp == ""
        assert ev.event_type == "UNKNOWN"


# ---------------------------------------------------------------------------
# LogEvent dataclass integrity
# ---------------------------------------------------------------------------
class TestLogEventDataclass:
    def test_is_dataclass(self):
        from dataclasses import fields
        field_names = {f.name for f in fields(LogEvent)}
        assert field_names == {"timestamp", "event_type", "filter_groups", "raw_line", "summary"}

    def test_filter_groups_is_list(self):
        line = _line("Creating new session: 1")
        ev = classify(line, TS)
        assert isinstance(ev.filter_groups, list)
