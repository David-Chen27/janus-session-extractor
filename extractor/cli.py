"""
cli.py — Command-line interface for the Janus session extractor.

Usage:
    python -m extractor --session SESSION_ID [options]
"""

import argparse
import re
import sys
from pathlib import Path

from extractor.event_classifier import classify
from extractor.file_discovery import discover_files
from extractor.formatter import format_raw, format_summary
from extractor.scanner import scan

# ---------------------------------------------------------------------------
# Filter group definitions
# ---------------------------------------------------------------------------

FILTER_GROUPS: dict[str, set[str] | None] = {
    "session":    {"SESSION_CREATED", "SESSION_DESTROYED", "JOIN"},
    "handle":     {"HANDLE_CREATED", "HANDLE_DETACH", "RESOURCE_CLEANUP"},
    "keepalive":  {"KEEPALIVE"},
    "webrtc":     {"PUBLISH", "WEBRTC_UP", "ICE_STATE"},
    "disconnect": {"ICE_STATE", "WS_CLOSED", "RESOURCE_CLEANUP"},
    "rtcp":       {"RTCP", "NACK"},
    "all":        None,  # None means no filtering
}

_VALID_FILTERS = set(FILTER_GROUPS.keys())

_SESSION_RE = re.compile(r'^[0-9]{10,20}$')

_LIST_FILTERS_OUTPUT = """\
session    SESSION_CREATED, SESSION_DESTROYED, JOIN
handle     HANDLE_CREATED, HANDLE_DETACH, RESOURCE_CLEANUP
keepalive  KEEPALIVE
webrtc     PUBLISH, WEBRTC_UP, ICE_STATE
disconnect ICE_STATE, WS_CLOSED, RESOURCE_CLEANUP
rtcp       RTCP, NACK
all        (everything)"""


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="extractor",
        description="Extract and classify Janus WebRTC session log events.",
    )
    parser.add_argument(
        "--session",
        metavar="SESSION_ID",
        help="Target session ID (10-20 digit integer, required unless --list-filters).",
    )
    parser.add_argument(
        "--logs",
        metavar="DIR",
        default="./logs/server-logs/",
        help="Log directory (default: ./logs/server-logs/).",
    )
    parser.add_argument(
        "--filter",
        metavar="GROUPS",
        help="Comma-separated list of filter groups.",
    )
    parser.add_argument(
        "--output",
        choices=["raw", "summary", "both"],
        default="both",
        help="Output format (default: both).",
    )
    parser.add_argument(
        "--list-filters",
        action="store_true",
        help="List available filter groups and exit.",
    )
    return parser


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _validate_session_id(value: str) -> None:
    if not _SESSION_RE.match(value):
        print(
            f'Error: invalid session ID "{value}" — expected 10–20 digit integer',
            file=sys.stderr,
        )
        sys.exit(1)


def _validate_filters(raw_filter: str) -> list[str]:
    groups = [g.strip() for g in raw_filter.split(",") if g.strip()]
    for g in groups:
        if g not in _VALID_FILTERS:
            valid_list = ", ".join(sorted(_VALID_FILTERS))
            print(
                f'Error: unknown filter "{g}". Valid filters: {valid_list}',
                file=sys.stderr,
            )
            sys.exit(1)
    return groups


# ---------------------------------------------------------------------------
# Progress callback
# ---------------------------------------------------------------------------

def _make_progress_callback(pass_num: int, total_passes: int):
    def _progress(filename: str, current: int, total: int) -> None:
        print(
            f"Pass {pass_num}/{total_passes}: {filename} [{current}/{total}]",
            file=sys.stderr,
        )
    return _progress


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    # --list-filters: print and exit immediately (no --session required)
    if args.list_filters:
        print(_LIST_FILTERS_OUTPUT)
        sys.exit(0)

    # --session is required unless --list-filters was given
    if not args.session:
        print(
            "Error: --session is required (or use --list-filters)",
            file=sys.stderr,
        )
        sys.exit(1)

    # Validate session ID
    _validate_session_id(args.session)
    session_id: str = args.session

    # Validate filters
    filter_groups: list[str] = []
    if args.filter:
        filter_groups = _validate_filters(args.filter)

    # Discover log files
    logs_dir = args.logs
    try:
        files = discover_files(logs_dir)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    # Progress callback: scan() calls it for each file in each pass (2 passes)
    # We track the pass number via a mutable container.
    _pass_state = {"current_pass": 1, "last_file_idx": None}
    total_files = len(files)

    def _progress(filename: str, current: int, total: int) -> None:
        # Detect pass boundary: current resets to 1 on the second pass
        if (
            _pass_state["last_file_idx"] is not None
            and current <= _pass_state["last_file_idx"]
        ):
            _pass_state["current_pass"] += 1
        _pass_state["last_file_idx"] = current
        p = _pass_state["current_pass"]
        print(f"Pass {p}/2: {filename} [{current}/{total}]", file=sys.stderr)

    # Run the two-pass scan
    matches, handle_ids, wss_pointers = scan(
        session_id,
        files,
        progress_callback=_progress if files else None,
    )

    # Report summary counts to stderr
    print(
        f"Found {len(handle_ids)} handle(s), {len(wss_pointers)} WSS pointer(s)"
        f" for session {session_id}.",
        file=sys.stderr,
    )

    # No matches → report and exit 1
    if not matches:
        print(
            f"No matches found for session {session_id}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Classify all matched lines
    events = [classify(raw_line, timestamp) for raw_line, timestamp in matches]

    # Apply filter if requested
    if filter_groups:
        # Build the union of allowed event_types from all requested groups
        # If any group is "all" (None), skip filtering entirely
        if "all" not in filter_groups:
            allowed_types: set[str] = set()
            for g in filter_groups:
                group_types = FILTER_GROUPS[g]
                if group_types is None:
                    # "all" — allow everything
                    allowed_types = None
                    break
                allowed_types |= group_types

            if allowed_types is not None:
                events = [
                    ev for ev in events
                    if set(ev.filter_groups) & allowed_types
                    or ev.event_type in allowed_types
                ]

    # After filtering, if no events remain treat as no matches
    if not events:
        print(
            f"No matches found for session {session_id}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Create output directory
    Path("output").mkdir(parents=True, exist_ok=True)

    output_mode = args.output

    if output_mode in ("raw", "both"):
        raw_path = Path("output") / f"{session_id}_raw.log"
        raw_content = format_raw(events)
        raw_path.write_text(raw_content, encoding="utf-8")

    if output_mode in ("summary", "both"):
        summary_path = Path("output") / f"{session_id}_summary.txt"
        summary_content = format_summary(session_id, handle_ids, events)
        summary_path.write_text(summary_content, encoding="utf-8")
        print(summary_content)
