"""Reject accidentally committed private state and restricted preview identifiers."""

import pathlib
import re
import subprocess
import sys

for file in subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0"):
    if not file:
        continue
    path = pathlib.Path(file)
    if (
        "private" in path.parts
        or path.suffix in {".sqlite", ".sqlite3", ".wav", ".mp3"}
        or (path.name.startswith(".env") and path.name != ".env.example")
    ):
        sys.exit("Private path tracked: " + file)
    if path.suffix in {".tsx", ".ts", ".md", ".py", ".json"} and path.name not in (
        "package-lock.json",
    ):
        if re.search(
            r"\bbulbul[\s:_-]+v\d+[\s:._-]+(?:pro|preview|beta)\b",
            path.read_text(encoding="utf8"),
            re.I,
        ):
            sys.exit("Restricted preview label in " + file)
print("Public source boundary passed.")
