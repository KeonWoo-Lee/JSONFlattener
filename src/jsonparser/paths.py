import re
from typing import Any

from .errors import ParserError

MISSING = object()


def segments(path: str) -> tuple[str, ...]:
    """Decode an RFC 6901 JSON Pointer. Empty string denotes the current value."""
    if path == "":
        return ()
    if not path.startswith("/") or re.search(r"~(?![01])", path):
        raise ParserError(f"Invalid JSON Pointer: {path!r}; use /user/name or '' for root")
    return tuple(s.replace("~1", "/").replace("~0", "~") for s in path[1:].split("/"))


def pointer(parts: tuple[str, ...]) -> str:
    return "".join("/" + p.replace("~", "~0").replace("/", "~1") for p in parts)


def resolve(value: Any, parts: tuple[str, ...]) -> Any:
    for part in parts:
        if value is MISSING or value is None:
            return MISSING
        if isinstance(value, dict):
            value = value.get(part, MISSING)
        elif isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", part):
            index = int(part)
            value = value[index] if index < len(value) else MISSING
        else:
            raise ParserError(f"Cannot traverse {part!r} through {type(value).__name__}")
    return value
