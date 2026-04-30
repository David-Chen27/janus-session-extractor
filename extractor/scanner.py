"""
scanner.py — Two-pass scanner for Janus session-related log lines.

Pass 1: Collect handle IDs and WSS pointers associated with the session.
Pass 2: Collect all lines that mention the session ID, any handle ID, or
        any WSS pointer.
"""

import re
from collections.abc import Callable
from pathlib import Path

from extractor.log_reader import read_lines

# Regex to extract handle_id from handle creation lines.
# Example: "[...] Creating new handle in session 1234567890123456: 9876543210123456; 0x..."
_HANDLE_RE = re.compile(r'Creating new handle in session \S+: (\d{10,20})')

# Regex to extract WSS pointer from session association lines.
# Example: "[...] [WSS-0x7c01a800ff50] Got session: 5403822363464006"
# Note: Accepts both lowercase and uppercase hex digits, as C printf may output either.
_WSS_RE = re.compile(r'\[(WSS-0x[0-9a-fA-F]+)\]')


def scan(
    session_id: str,
    files: list[Path],
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> tuple[list[tuple[str, str]], set[str], set[str]]:
    """
    Two-pass scan of log files, returning (matches, handle_ids, wss_pointers).

    Pass 1: Scan all files, for each line:
      - If it matches "Creating new handle in session {session_id}: {handle_id}"
        → extract handle_id (pure numeric string, 10-20 digits), add to handle_ids set
      - If it matches a WSS pointer association line that contains session_id,
        extract the WSS pointer (e.g. "WSS-0x7c01a800ff50") and add to wss_pointers set

    Pass 2:
      search_terms = {session_id} | handle_ids | wss_pointers
      For each line: if any(term in line for term in search_terms) → collect (line, timestamp)

    Args:
        session_id: Target session ID (numeric string).
        files: Sorted list of log file paths (from file_discovery).
        progress_callback: Optional; called as callback(filename, current, total)
                           at the start of each file during each pass.

    Returns:
        (matches, handle_ids, wss_pointers)
        matches: list of (raw_line, timestamp) tuples in scan order.
    """
    total = len(files)
    handle_ids: set[str] = set()
    wss_pointers: set[str] = set()

    # ------------------------------------------------------------------
    # Pass 1: discover handle IDs and WSS pointers for this session
    # ------------------------------------------------------------------
    for idx, file_path in enumerate(files, start=1):
        if progress_callback is not None:
            progress_callback(file_path.name, idx, total)

        for line, _timestamp in read_lines(file_path):
            # Check for handle creation lines
            if session_id in line:
                m = _HANDLE_RE.search(line)
                if m:
                    handle_ids.add(m.group(1))

            # Check for WSS pointer association lines
            if session_id in line:
                wm = _WSS_RE.search(line)
                if wm:
                    wss_pointers.add(wm.group(1))

    # ------------------------------------------------------------------
    # Pass 2: collect all lines matching any search term
    # ------------------------------------------------------------------
    search_terms: set[str] = {session_id} | handle_ids | wss_pointers
    matches: list[tuple[str, str]] = []

    for idx, file_path in enumerate(files, start=1):
        if progress_callback is not None:
            progress_callback(file_path.name, idx, total)

        for line, timestamp in read_lines(file_path):
            if any(term in line for term in search_terms):
                matches.append((line, timestamp))

    return matches, handle_ids, wss_pointers
