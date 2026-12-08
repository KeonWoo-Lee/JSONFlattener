import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import TextIO

from .engine import scalar_text
from .errors import ParserError
from .models import Plan


def sam_line(fields: list[str], delimiter: str) -> str:
    """Match tshdf VARIABLE SAM escaping and ambiguous-delimiter rejection."""
    escaped = []
    for index, value in enumerate(fields):
        value = value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
        boundary = value + (delimiter if index + 1 < len(fields) else "")
        found = boundary.find(delimiter)
        if found != -1 and found < len(value):
            raise ParserError(
                f"Field {index + 1} contains or overlaps the SAM delimiter {delimiter!r}"
            )
        escaped.append(value)
    return delimiter.join(escaped) + "\n"


def write_rows(rows: Iterable[dict], plan: Plan, target: TextIO) -> int:
    count = 0
    for row in rows:
        fields = [scalar_text(row[c.name]) for c in plan.columns]
        try:
            target.write(sam_line(fields, plan.sam.delimiter))
        except ParserError as exc:
            raise ParserError(f"Output row {count + 1}: {exc}") from exc
        count += 1
    return count


def atomic_text(path: Path, write, overwrite=False):
    """Stage beside the destination; publish only after the callback succeeds."""
    if path.exists() and not overwrite:
        raise ParserError(f"Output already exists: {path}; use --overwrite")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=".jsonparser-",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            result = write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            # Atomic publication refuses even a concurrently created destination.
            os.link(temporary, path)
        return result
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_file(rows: Iterable[dict], plan: Plan, path: Path, overwrite=False):
    return atomic_text(path, lambda stream: write_rows(rows, plan, stream), overwrite)
