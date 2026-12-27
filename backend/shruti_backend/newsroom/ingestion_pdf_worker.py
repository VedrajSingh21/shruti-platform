"""One-shot PDF text worker, invoked without provider configuration or user shell."""

import json
import sys

from .ingestion_parsers import MAX_BYTES, InvalidDocument, pdf, result


def main():
    try:
        import resource
    except ImportError:  # Windows: parent timeout and filter bounds remain enforced.
        resource = None
    if resource:
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("PDF exceeds bounds.")
    try:
        extracted = pdf(raw)
    except (InvalidDocument, MemoryError, RecursionError):
        extracted = result(
            [], ["PDF rejected or exceeds safe parser limits."], empty="unreadable"
        )
    sys.stdout.buffer.write(json.dumps(extracted, ensure_ascii=False).encode())


if __name__ == "__main__":
    main()
