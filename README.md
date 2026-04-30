# janus-session-extractor

A Python CLI tool that extracts all log entries for a given Janus WebRTC Server session ID from large, rotated log files. Produces both a raw log and a structured summary report.

## Requirements

- Python 3.10+
- No external dependencies (stdlib only)

## Setup

```bash
git clone <repo-url>
cd janus-session-extractor

# Place your Janus log files under logs/server-logs/
# Expected filenames:
#   janus.log
#   janus.log-YYYYMMDDHHNN
#   janus.log-YYYYMMDDHHNN.gz
```

## Usage

```bash
# Basic — scans ./logs/server-logs/, writes output to ./output/
python -m extractor --session 5403822363464006

# Specify a custom log directory
python -m extractor --session 5403822363464006 --logs /path/to/logs/

# Filter by event type
python -m extractor --session 5403822363464006 --filter keepalive
python -m extractor --session 5403822363464006 --filter disconnect,webrtc

# Control output format (default: both)
python -m extractor --session 5403822363464006 --output raw
python -m extractor --session 5403822363464006 --output summary
python -m extractor --session 5403822363464006 --output both

# List available filter groups
python -m extractor --list-filters
```

## Output

Running the tool produces:

| File | Contents |
|---|---|
| `output/{session_id}_raw.log` | All matching log lines, chronological order |
| `output/{session_id}_summary.txt` | Structured event timeline table |

The summary table is also printed to stdout. Progress is written to stderr.

### Example summary

```
[Janus Session Analysis Report]
Session ID: 5403822363464006
Handles:    [2493762975633924]

TIME (2026-04-30)    | EVENT TYPE          | SUMMARY
====================================================================================
10:52:36             | SESSION_CREATED     | Creating new session: 5403822363464006
10:52:36             | HANDLE_CREATED      | handle: 2493762975633924
10:52:36             | JOIN                | room: 3208, display: CAM-C8D-03
10:52:36             | PUBLISH             | audio: true, video: true
10:53:36–11:59:36    | KEEPALIVE           | (recurring, 89 total)
12:00:03             | SESSION_DESTROYED   | Destroying session 5403822363464006
====================================================================================
Total duration: ~67 minutes | Total lines matched: 312
```

## Filter Groups

| Filter | Event Types |
|---|---|
| `session` | SESSION_CREATED, SESSION_DESTROYED, JOIN |
| `handle` | HANDLE_CREATED, HANDLE_DETACH, RESOURCE_CLEANUP |
| `keepalive` | KEEPALIVE |
| `webrtc` | PUBLISH, WEBRTC_UP, ICE_STATE |
| `disconnect` | ICE_STATE, WS_CLOSED, RESOURCE_CLEANUP |
| `rtcp` | RTCP, NACK |
| `all` | everything (default) |

## Running Tests

```bash
# Copy real log snippets into tests/fixtures/ before running
python -m pytest tests/
```

> Test fixtures are not included in the repository. Copy relevant snippets from `logs/server-logs/` into `tests/fixtures/` locally.
