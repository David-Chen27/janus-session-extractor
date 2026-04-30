"""
file_discovery.py — Discover and sort Janus WebRTC Server log files.

Supported filename formats:
  - janus.log-YYYYMMDDHHNN.gz   (compressed rotated)
  - janus.log-YYYYMMDDHHNN      (plain text rotated)
  - janus.log                   (active log, always sorted last)
"""

from pathlib import Path
import re

# Matches rotated log files: janus.log-YYYYMMDDHHNN or janus.log-YYYYMMDDHHNN.gz
_ROTATED_PATTERN = re.compile(r'^janus\.log-(\d{12})(\.gz)?$')

# Matches the active log file
_ACTIVE_NAME = "janus.log"


def discover_files(log_dir: str | Path) -> list[Path]:
    """
    Find all Janus log files under log_dir, sorted in chronological order.

    Supported filename formats:
    - janus.log-YYYYMMDDHHNN.gz  (compressed rotated)
    - janus.log-YYYYMMDDHHNN     (plain text rotated)
    - janus.log                  (active, always last)

    Sorting rules:
    - Rotated files are sorted by the timestamp in the filename
      (lexicographic order == chronological order given the fixed format).
    - janus.log (no suffix) is always placed after all rotated files.
    - Files that match none of the formats are silently ignored.
    - Symbolic links are ignored.

    Args:
        log_dir: Path to the directory containing Janus log files.

    Returns:
        list[Path]: Time-ordered list of matched file paths.

    Raises:
        FileNotFoundError: If log_dir does not exist.
    """
    log_dir = Path(log_dir)

    if not log_dir.exists():
        raise FileNotFoundError(f"Log directory does not exist: {log_dir}")

    if not log_dir.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {log_dir}")

    rotated: list[Path] = []
    active: Path | None = None

    for entry in log_dir.iterdir():
        # Skip symbolic links
        if entry.is_symlink():
            continue

        # Skip directories (e.g. a subdir named janus.log-YYYYMMDDHHNN)
        if not entry.is_file():
            continue

        name = entry.name

        if name == _ACTIVE_NAME:
            active = entry
        elif _ROTATED_PATTERN.match(name):
            rotated.append(entry)
        # else: unrecognised filename — ignore

    # Sort rotated files lexicographically (== chronologically for fixed-width timestamp)
    rotated.sort(key=lambda p: p.name)

    return rotated + ([active] if active is not None else [])
