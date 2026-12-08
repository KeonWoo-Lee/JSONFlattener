from collections.abc import Iterator
from typing import Any, BinaryIO

import ijson
import simplejson as json
from ijson.common import ObjectBuilder

from .errors import ParserError
from .paths import segments


def _subtree(first, events, build: bool = True):
    builder = ObjectBuilder() if build else None
    event, value = first
    if builder:
        builder.event(event, value)
    depth = int(event in ("start_map", "start_array"))
    while depth:
        event, value = next(events)
        if builder:
            builder.event(event, value)
        depth += (event in ("start_map", "start_array")) - (event in ("end_map", "end_array"))
    return builder.value if builder else None


def _records(first, events, path: tuple[str, ...]):
    event, value = first
    if path:
        found = False
        if event == "start_map":
            for kind, key in events:
                if kind == "end_map":
                    break
                child = next(events)
                if key == path[0]:
                    if found:
                        raise ParserError("Duplicate key on records_path")
                    found = True
                    yield from _records(child, events, path[1:])
                else:
                    _subtree(child, events, build=False)
        elif event == "start_array" and path[0].isdigit():
            index = 0
            for child in events:
                if child[0] == "end_array":
                    break
                if str(index) == path[0]:
                    found = True
                    yield from _records(child, events, path[1:])
                else:
                    _subtree(child, events, build=False)
                index += 1
        else:
            raise ParserError(f"records_path crosses a non-container at {path[0]!r}")
        if not found:
            raise ParserError(f"records_path not found at {path[0]!r}")
    elif event == "start_array":
        for child in events:
            if child[0] == "end_array":
                break
            yield _object(_subtree(child, events))
    else:
        yield _object(_subtree(first, events))


def _object(value):
    if not isinstance(value, dict):
        raise ParserError("Each input record must be a JSON object")
    return value


def read_records(
    source: BinaryIO, input_format: str = "json", records_path: str = ""
) -> Iterator[dict[str, Any]]:
    """Keep at most one selected record in memory; fully validate on exhaustion."""
    parts = segments(records_path)
    offset = source.tell()
    if source.read(3) != b"\xef\xbb\xbf":
        source.seek(offset)
    try:
        if input_format == "jsonl":
            if parts:
                raise ParserError("records_path is only supported for JSON documents")
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    yield _object(json.loads(line, use_decimal=True, allow_nan=False))
                except ValueError as exc:
                    raise ParserError(f"JSONL line {line_number}: {exc}") from exc
        elif input_format == "json":
            events = iter(ijson.basic_parse(source))
            first = next(events, None)
            if first is None:
                raise ParserError("The input is empty")
            yield from _records(first, events, parts)
            if next(events, None) is not None:
                raise ParserError("Only one JSON document is allowed; use jsonl for line records")
        else:
            raise ParserError(f"Unsupported input format: {input_format}")
    except (ijson.JSONError, StopIteration, UnicodeError) as exc:
        raise ParserError(f"Invalid JSON: {exc}") from exc


def detect_format(filename: str | None) -> str:
    return "jsonl" if (filename or "").lower().endswith((".jsonl", ".ndjson")) else "json"
