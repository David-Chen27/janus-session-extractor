# Janus Session Extractor — Design Spec
Date: 2026-04-30

## Overview

A Python CLI tool that takes a `session_id` and extracts all related log entries from Janus WebRTC Server log files. Supports filtering by event type and produces both raw log output and a structured summary report.

---

## Background & Constraints

### Log File Sources

Located under `logs/server-logs/`:

| Filename pattern | Type | Size |
|---|---|---|
| `janus.log` | Plain text, actively written | ~2.8 GB |
| `janus.log-YYYYMMDDHHNN` | Plain text, rotated | ~3.3 GB |
| `janus.log-YYYYMMDDHHNN.gz` | gzip compressed, rotated | 72–209 MB compressed |

### Log Line Format

```
[Thu Apr 30 10:52:36 2026] <message>
```

Messages fall into two categories:
1. Lines containing `session_id` explicitly (JSON or text)
2. Lines prefixed with `[handle_id]` — no session_id present

### Session → Handle Relationship

- One session has one or more handles
- Example: session `6673740844285539` → handles `4852197324861312`, `881966095965346`
- Handle lifecycle: `Creating new handle in session {session_id}: {handle_id}`

### Memory Addresses Are NOT Search Indexes

Lines contain C memory pointers like `0x7c01a800ff50`. These are reused across sessions after destruction and must not be used as search terms.

---

## Architecture

```
janus-session-extractor/
├── extractor/
│   ├── file_discovery.py   # Find and sort all log files by timestamp
│   ├── log_reader.py       # Stream lines from plain text or .gz files
│   ├── scanner.py          # Two-pass extraction logic
│   ├── event_classifier.py # Classify raw lines into typed events
│   ├── formatter.py        # Render raw or summary output
│   └── cli.py              # CLI entry point (argparse)
├── tests/
├── output/                 # Auto-generated output files
└── logs/
    ├── server-logs/
    ├── client-logs/
    └── example-logs/
```

### Module Responsibilities

| Module | Input | Output |
|---|---|---|
| `file_discovery` | log directory path | time-sorted file list (plain + .gz) |
| `log_reader` | single file path | yields lines as strings |
| `scanner` | session_id + file list | Pass 1: handle_ids set; Pass 2: raw lines |
| `event_classifier` | raw line | LogEvent with type and summary |
| `formatter` | list of LogEvents | raw text or summary table string |
| `cli` | CLI args | orchestrates all modules, writes output files |

---

## Two-Pass Streaming Algorithm

Both passes stream line-by-line to keep memory usage constant regardless of file size.

### Pass 1 — Discover Handle IDs

Scan all files sequentially. For each line matching:
```
Creating new handle in session {session_id}: {handle_id}
```
Collect `handle_id` into a set.

### Pass 2 — Collect Matching Lines

```
search_terms = {session_id} ∪ handle_ids
```

For each line in all files: if any search term appears as a substring → collect the line.

Handle IDs are 15–16 digit integers. Simple substring search is precise enough (collision probability negligible).

---

## CLI Interface

```bash
# Basic usage — searches ./logs/server-logs/, outputs both formats
python -m extractor --session 5403822363464006

# Specify log directory
python -m extractor --session 5403822363464006 --logs ./logs/server-logs/

# Filter by event type (comma-separated)
python -m extractor --session 5403822363464006 --filter keepalive
python -m extractor --session 5403822363464006 --filter disconnect,webrtc

# Output format control
python -m extractor --session 5403822363464006 --output raw
python -m extractor --session 5403822363464006 --output summary
python -m extractor --session 5403822363464006 --output both  # default

# List available filter types
python -m extractor --list-filters
```

### Default Output Behavior

When run without `--output` flag, the tool:
1. Prints the summary table to stdout
2. Writes `output/{session_id}_raw.log` — all matching raw lines
3. Writes `output/{session_id}_summary.txt` — the summary table

---

## Event Classification

Classification uses substring matching (no regex) for performance.

| Event Type | Filter Group | Trigger Keywords |
|---|---|---|
| `SESSION_CREATED` | `session` | `"Creating new session:"` |
| `SESSION_DESTROYED` | `session` | `"Destroying session"` |
| `HANDLE_CREATED` | `handle` | `"Creating new handle in session"` |
| `HANDLE_DETACH` | `handle` | `"Handle detached"`, `"Telling the plugin about the handle detach"` |
| `RESOURCE_CLEANUP` | `handle` | `"Handle and related resources freed"`, `"Handle thread ended"` |
| `KEEPALIVE` | `keepalive` | `"keepalive"`, `"Got a keep-alive"` |
| `JOIN` | `session` | `"\"request\": \"join\""` |
| `PUBLISH` | `webrtc` | `"\"request\": \"publish\""` |
| `WEBRTC_UP` | `webrtc` | `"webrtcup"` |
| `ICE_STATE` | `webrtc` | `"iceConnectionState"`, `"WebRTC resources freed"` |
| `WS_CLOSED` | `disconnect` | `"WS connection down"`, `"Destroying WebSocket client"` |
| `RTCP` | `rtcp` | `"Got video RTCP"`, `"Got an RTCP packet"` |
| `NACK` | `rtcp` | `"NACK"`, `"Retransmitted"`, `"Can't retransmit"` |
| `UNKNOWN` | `all` | anything unmatched |

### Filter Groups

| `--filter` value | Included event types |
|---|---|
| `session` | SESSION_CREATED, SESSION_DESTROYED, JOIN |
| `handle` | HANDLE_CREATED, HANDLE_DETACH, RESOURCE_CLEANUP |
| `keepalive` | KEEPALIVE |
| `webrtc` | PUBLISH, WEBRTC_UP, ICE_STATE |
| `disconnect` | ICE_STATE, WS_CLOSED, RESOURCE_CLEANUP |
| `rtcp` | RTCP, NACK |
| `all` | everything (default) |

### LogEvent Data Structure

```python
@dataclass
class LogEvent:
    timestamp: str      # "Thu Apr 30 10:52:36 2026"
    event_type: str     # "SESSION_CREATED"
    filter_group: str   # "session"
    raw_line: str       # full original log line
    summary: str        # short description for summary table
```

---

## Output Formats

### Raw Output (`_raw.log`)

All matching lines verbatim, in chronological order:
```
[Thu Apr 30 10:52:36 2026] Creating new session: 5403822363464006; 0x7c01a800ff50
[Thu Apr 30 10:52:36 2026] Creating new handle in session 5403822363464006: 2493762975633924
...
```

### Summary Output (`_summary.txt`)

```
[Janus Session Analysis Report]
Session ID: 5403822363464006
Handles:    [2493762975633924]

TIME (2026-04-30)    | EVENT TYPE          | SUMMARY
====================================================================================
10:52:36             | SESSION_CREATED     | Creating new session: 5403822363464006
10:52:36             | HANDLE_CREATED      | handle: 2493762975633924
10:52:36             | JOIN                | room: 1234, display: CAM-C8D-03
10:52:36             | PUBLISH             | video: h264, bitrate: 5000000
10:53:36             | KEEPALIVE           | (recurring, 89 total)
...
12:00:03             | SESSION_DESTROYED   | Destroying session 5403822363464006
====================================================================================
Total duration: ~67 minutes | Total lines matched: 312
```

---

## Testing Strategy

Unit tests use real log snippets extracted from `logs/server-logs/` as fixtures, covering:
- Pass 1: correctly identifies all handle_ids for a given session_id
- Pass 2: collects all lines containing session_id or any handle_id
- Event classification: each event type correctly identified
- File discovery: sorts mixed plain text and .gz files by timestamp
- Formatter: raw and summary output match expected structure
