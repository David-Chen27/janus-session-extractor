"""
formatter.py — Format a list of LogEvents into raw or summary output.

Usage:
    from extractor.formatter import format_raw, format_summary
"""

from extractor.event_classifier import LogEvent

_SEPARATOR = "=" * 84
_TIME_WIDTH = 21
_TYPE_WIDTH = 20

# Event types that belong to the "rtcp group" and should be collapsed together.
_RTCP_GROUP = {"RTCP", "NACK"}


def format_raw(events: list[LogEvent]) -> str:
    """Return all raw_line values joined into a single string (preserving original newlines)."""
    return "".join(ev.raw_line for ev in events)


def _first_valid_date(events: list[LogEvent]) -> str:
    """Return the date string inferred from the first event that has a timestamp."""
    import re

    date_pattern = re.compile(
        r'\[\w{3} (\w{3})\s+(\d{1,2}) \d{2}:\d{2}:\d{2} (\d{4})\]'
    )
    month_map = {
        "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
        "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
        "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
    }
    for ev in events:
        if ev.timestamp:
            m = date_pattern.search(ev.raw_line)
            if m:
                month_str, day_str, year_str = m.group(1), m.group(2), m.group(3)
                month_num = month_map.get(month_str, "??")
                day_padded = day_str.zfill(2)
                return f"{year_str}-{month_num}-{day_padded}"
    return "----"


def _ts_to_minutes(ts: str) -> float | None:
    """Convert 'HH:MM:SS' to total minutes (float), or None if invalid."""
    parts = ts.split(":")
    if len(parts) != 3:
        return None
    try:
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
        return h * 60.0 + m + s / 60.0
    except ValueError:
        return None


def format_summary(
    session_id: str,
    handle_ids: set[str],
    events: list[LogEvent],
) -> str:
    """
    Return a formatted summary table string.

    Collapsing rules:
    - KEEPALIVE events are collapsed into a single row placed at the position
      of the first KEEPALIVE event.
    - RTCP + NACK events are collapsed into a single row (rtcp group) placed
      at the position of the first such event.

    The header shows the date inferred from the first event that has a
    recognisable timestamp; "----" is used when none can be found.
    """
    # -----------------------------------------------------------------------
    # Infer date from raw lines
    # -----------------------------------------------------------------------
    date_str = _first_valid_date(events)

    # -----------------------------------------------------------------------
    # Build collapsed row list
    # -----------------------------------------------------------------------
    # Each entry in `rows` is a tuple: (time_col, type_col, summary_col)
    # We process events in order, collapsing KEEPALIVE and RTCP/NACK groups.

    keepalive_events: list[LogEvent] = [ev for ev in events if ev.event_type == "KEEPALIVE"]
    rtcp_events: list[LogEvent] = [ev for ev in events if ev.event_type in _RTCP_GROUP]

    # Track whether we have already emitted the collapsed row.
    keepalive_emitted = False
    rtcp_emitted = False

    rows: list[tuple[str, str, str]] = []

    for ev in events:
        if ev.event_type == "KEEPALIVE":
            if not keepalive_emitted:
                keepalive_emitted = True
                # Build collapsed KEEPALIVE row
                if keepalive_events:
                    first_ts = keepalive_events[0].timestamp
                    last_ts = keepalive_events[-1].timestamp
                    count = len(keepalive_events)
                    if count == 1 or first_ts == last_ts:
                        time_col = first_ts
                    else:
                        time_col = f"{first_ts}–{last_ts}"
                    summary_col = f"(recurring, {count} total)"
                else:
                    time_col = ev.timestamp
                    summary_col = "(recurring, 1 total)"
                rows.append((time_col, "KEEPALIVE", summary_col))
            # Skip subsequent KEEPALIVE events (already collapsed)
            continue

        if ev.event_type in _RTCP_GROUP:
            if not rtcp_emitted:
                rtcp_emitted = True
                # Build collapsed RTCP/NACK row
                if rtcp_events:
                    first_ts = rtcp_events[0].timestamp
                    last_ts = rtcp_events[-1].timestamp
                    count = len(rtcp_events)
                    if count == 1 or first_ts == last_ts:
                        time_col = first_ts
                    else:
                        time_col = f"{first_ts}–{last_ts}"
                    summary_col = f"(recurring, {count} total)"
                else:
                    time_col = ev.timestamp
                    summary_col = "(recurring, 1 total)"
                rows.append((time_col, "RTCP/NACK", summary_col))
            continue

        # Normal event
        rows.append((ev.timestamp, ev.event_type, ev.summary))

    # -----------------------------------------------------------------------
    # Calculate total duration
    # -----------------------------------------------------------------------
    valid_timestamps = [ev.timestamp for ev in events if ev.timestamp]
    duration_str = "N/A"
    if len(valid_timestamps) >= 2:
        first_min = _ts_to_minutes(valid_timestamps[0])
        last_min = _ts_to_minutes(valid_timestamps[-1])
        if first_min is not None and last_min is not None:
            duration_minutes = last_min - first_min
            if duration_minutes < 0:
                # Handle day rollover (midnight crossing)
                duration_minutes += 24 * 60
            duration_str = f"~{round(duration_minutes)} minutes"
    elif len(valid_timestamps) == 1:
        duration_str = "~0 minutes"

    total_lines = len(events)

    # -----------------------------------------------------------------------
    # Format handles
    # -----------------------------------------------------------------------
    if handle_ids:
        handles_str = "[" + ", ".join(sorted(handle_ids)) + "]"
    else:
        handles_str = "[]"

    # -----------------------------------------------------------------------
    # Assemble output
    # -----------------------------------------------------------------------
    col_header = (
        f"{'TIME (YYYY-MM-DD)':<{_TIME_WIDTH}}| "
        f"{'EVENT TYPE':<{_TYPE_WIDTH}}| SUMMARY"
    )

    lines_out: list[str] = []
    lines_out.append("[Janus Session Analysis Report]")
    lines_out.append(f"Session ID: {session_id}")
    lines_out.append(f"Handles:    {handles_str}")
    lines_out.append("")
    lines_out.append(col_header)
    lines_out.append(_SEPARATOR)

    for time_col, type_col, summary_col in rows:
        # Prefix date to first column header but only show time in data rows
        # (date shown in header above; time_col already is just HH:MM:SS or a range)
        time_display = time_col if time_col else ""
        line = (
            f"{time_display:<{_TIME_WIDTH}}| "
            f"{type_col:<{_TYPE_WIDTH}}| {summary_col}"
        )
        lines_out.append(line)

    lines_out.append(_SEPARATOR)
    lines_out.append(
        f"Total duration: {duration_str} | Total lines matched: {total_lines}"
    )

    return "\n".join(lines_out)
