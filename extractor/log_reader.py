"""
log_reader.py — Stream a single log file (plain text or .gz) and yield
(line, timestamp) tuples with timestamp carry-forward.
"""

import gzip
import re
from collections.abc import Iterator
from pathlib import Path

# Matches the full "[Wed Apr  1 10:52:36 2026]" prefix at line start.
_TS_RE = re.compile(r'^\[\w{3} \w{3} +\d{1,2} (\d{2}:\d{2}:\d{2}) \d{4}\]')


def read_lines(file_path: str | Path) -> Iterator[tuple[str, str]]:
    """
    Stream a log file, yielding (line, timestamp) for every line.

    - plain text: open(f, encoding='utf-8', errors='replace')
    - .gz:        gzip.open(f, 'rt', encoding='utf-8', errors='replace')

    Timestamp carry-forward rules:
    - If a line starts with a recognised "[DDD MMM DD HH:MM:SS YYYY]" header,
      the HH:MM:SS portion becomes the new last_timestamp.
    - Continuation lines (no such header) reuse the previous last_timestamp.
    - Initial last_timestamp is "".

    Args:
        file_path: Path to the log file (.gz or plain text).

    Yields:
        (line, timestamp): line is the raw line including any newline;
                           timestamp is "HH:MM:SS" or "".

    Raises:
        FileNotFoundError: if the file does not exist.
    """
    file_path = Path(file_path)

    last_timestamp: str = ""

    if file_path.suffix == ".gz":
        try:
            fh = gzip.open(file_path, "rt", encoding="utf-8", errors="replace")
        except FileNotFoundError:
            raise FileNotFoundError(f"Log file not found: {file_path}") from None
    else:
        try:
            fh = open(file_path, encoding="utf-8", errors="replace")
        except FileNotFoundError:
            raise FileNotFoundError(f"Log file not found: {file_path}") from None

    with fh:
        for line in fh:
            m = _TS_RE.match(line)
            if m:
                last_timestamp = m.group(1)
            yield line, last_timestamp
