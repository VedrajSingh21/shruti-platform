"""Create a consistent private SQLite backup with SQLite's online backup API."""
import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def backup(source: Path, target: Path):
    source, target = source.resolve(), target.resolve()
    if not source.is_file() or source == target or target.exists():
        raise ValueError("Source must exist and target must be a new file.")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".shruti-backup-", dir=target.parent)
    os.close(fd)
    temp = Path(name)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(temp)) as dest:
                src.backup(dest)
                if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Backup integrity check failed.")
                if dest.execute("PRAGMA foreign_key_check").fetchone():
                    raise RuntimeError("Backup foreign key check failed.")
        # Publish without overwriting any existing backup, even if concurrently created.
        os.link(temp, target)
        return target
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    backup(args.source, args.target)
    print("Private database backup verified. Store it securely; it contains private data.")
