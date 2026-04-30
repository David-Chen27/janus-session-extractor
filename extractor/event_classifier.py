"""
event_classifier.py — Classify a raw Janus log line into a LogEvent.

Usage:
    from extractor.event_classifier import classify, LogEvent

    event = classify(raw_line, timestamp)
"""

import json
import re
from dataclasses import dataclass


@dataclass
class LogEvent:
    timestamp: str           # "10:52:36" or ""
    event_type: str          # "SESSION_CREATED" etc.
    filter_groups: list[str] # e.g. ["session"] or ["webrtc", "disconnect"]
    raw_line: str            # full original line
    summary: str             # human-readable summary


# ---------------------------------------------------------------------------
# Classification table: (event_type, filter_groups, [trigger_substrings])
# Order matters — first match wins.
# ---------------------------------------------------------------------------
_RULES: list[tuple[str, list[str], list[str]]] = [
    ("SESSION_CREATED",  ["session"],               ["Creating new session:"]),
    ("SESSION_DESTROYED",["session"],               ["Destroying session"]),
    ("HANDLE_CREATED",   ["handle"],                ["Creating new handle in session"]),
    ("HANDLE_DETACH",    ["handle"],                ["Handle detached",
                                                     "Telling the plugin about the handle detach"]),
    ("RESOURCE_CLEANUP", ["handle", "disconnect"],  ["Handle and related resources freed",
                                                     "Handle thread ended"]),
    ("KEEPALIVE",        ["keepalive"],             ["keepalive", "Got a keep-alive"]),
    ("JOIN",             ["session"],               ['"request":"join"']),
    ("PUBLISH",          ["webrtc"],                ['"request":"publish"']),
    ("WEBRTC_UP",        ["webrtc"],                ["webrtcup"]),
    ("ICE_STATE",        ["webrtc", "disconnect"],  ["WebRTC resources freed"]),
    ("WS_CLOSED",        ["disconnect"],            ["WS connection down",
                                                     "Destroying WebSocket client"]),
    ("RTCP",             ["rtcp"],                  ["Got video RTCP", "Got an RTCP packet"]),
    ("NACK",             ["rtcp"],                  ["NACK", "Retransmitted", "Can't retransmit"]),
]


def _extract_after(line: str, prefix: str) -> str:
    """Return everything after the first occurrence of *prefix* in *line*."""
    idx = line.find(prefix)
    if idx == -1:
        return ""
    return line[idx + len(prefix):]


def _first_json_object(line: str) -> dict | None:
    """Find the first '{' in *line* and try to parse a JSON object from there.

    Uses raw_decode so trailing text after the JSON object is ignored.
    """
    idx = line.find("{")
    if idx == -1:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(line, idx)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _strip_timestamp(line: str) -> str:
    """Remove a leading '[Weekday Mon DD HH:MM:SS YYYY] ' prefix if present."""
    return re.sub(r'^\[\w{3} \w{3} +\d{1,2} \d{2}:\d{2}:\d{2} \d{4}\]\s*', '', line)


def _build_summary(event_type: str, raw_line: str, matched_keyword: str) -> str:
    """Build the summary string for a classified event."""

    if event_type == "SESSION_CREATED":
        return _extract_after(raw_line, "Creating new session: ").strip()

    if event_type == "SESSION_DESTROYED":
        return _extract_after(raw_line, "Destroying session ").strip()

    if event_type == "HANDLE_CREATED":
        # Last ": " segment, stripped of "; 0x…" suffix
        idx = raw_line.rfind(": ")
        if idx != -1:
            tail = raw_line[idx + 2:].strip()
            # Remove "; 0x..." suffix if present
            tail = re.sub(r'\s*;\s*0x[0-9a-fA-F]+.*$', '', tail).strip()
            return tail
        return _strip_timestamp(raw_line)[:80]

    if event_type == "HANDLE_DETACH":
        return "Handle detached"

    if event_type == "RESOURCE_CLEANUP":
        return "Resources freed"

    if event_type == "KEEPALIVE":
        return "(recurring)"

    if event_type == "JOIN":
        obj = _first_json_object(raw_line)
        if obj is not None:
            try:
                body = obj.get("body", obj)
                room = body["room"]
                display = body["display"]
                return f"room: {room}, display: {display}"
            except (KeyError, TypeError, AttributeError):
                pass
        return raw_line[:80]

    if event_type == "PUBLISH":
        obj = _first_json_object(raw_line)
        if obj is not None:
            try:
                body = obj.get("body", obj)
                audio = body["audio"]
                video = body["video"]
                return f"audio: {audio}, video: {video}"
            except (KeyError, TypeError, AttributeError):
                pass
        return raw_line[:80]

    if event_type == "WEBRTC_UP":
        return "WebRTC up"

    if event_type == "ICE_STATE":
        return "WebRTC resources freed"

    if event_type == "WS_CLOSED":
        return matched_keyword

    if event_type == "RTCP":
        return "RTCP packet"

    if event_type == "NACK":
        return matched_keyword

    # UNKNOWN — strip leading timestamp prefix and return first 80 chars
    return _strip_timestamp(raw_line)[:80]


def classify(raw_line: str, timestamp: str) -> "LogEvent":
    """
    Classify *raw_line* and return a LogEvent.

    Parameters
    ----------
    raw_line:  The full, unmodified log line (may include trailing newline).
    timestamp: "HH:MM:SS" string (or "" for lines without a recognised header).
    """
    for event_type, filter_groups, keywords in _RULES:
        for kw in keywords:
            if kw in raw_line:
                summary = _build_summary(event_type, raw_line, kw)
                return LogEvent(
                    timestamp=timestamp,
                    event_type=event_type,
                    filter_groups=filter_groups,
                    raw_line=raw_line,
                    summary=summary,
                )

    # Nothing matched → UNKNOWN
    summary = _build_summary("UNKNOWN", raw_line, "")
    return LogEvent(
        timestamp=timestamp,
        event_type="UNKNOWN",
        filter_groups=["all"],
        raw_line=raw_line,
        summary=summary,
    )
