from itertools import islice

from .engine import dumps, scalar_text
from .errors import ParserError
from .paths import pointer


def _kind(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, dict):
        return "object"
    if isinstance(value, list):
        return "array"
    if isinstance(value, str):
        return "string"
    return "number"


def inspect_records(records, sample: int | None = None):
    """Observe structure across all records, or an explicitly bounded sample."""
    if sample is not None and sample < 1:
        raise ParserError("sample must be positive")
    fields = {}
    count = 0

    def visit(value, parts, in_array, seen):
        path = pointer(parts)
        kind = _kind(value)
        field = fields.setdefault(
            path,
            {
                "path": path,
                "types": set(),
                "records_present": 0,
                "values_seen": 0,
                "null_values": 0,
                "max_utf8_bytes": 0,
                "examples": [],
                "through_array": False,
                "array_item_types": set(),
            },
        )
        field["types"].add(kind)
        field["through_array"] |= in_array
        field["values_seen"] += 1
        field["null_values"] += value is None
        if path not in seen:
            field["records_present"] += 1
            seen.add(path)
        if kind not in ("object", "array"):
            field["max_utf8_bytes"] = max(
                field["max_utf8_bytes"], len(scalar_text(value).encode("utf-8"))
            )
        if len(field["examples"]) < 3:
            if kind == "object":
                example = "<object>"
            elif kind == "array":
                example = f"<array: {len(value)} items>"
            else:
                example = dumps(value)
                example = example[:120] + ("…" if len(example) > 120 else "")
            if example not in field["examples"]:
                field["examples"].append(example)
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, parts + (key,), in_array, seen)
        elif isinstance(value, list):
            array_children(value, parts, seen, field)

    def array_children(values, parts, seen, field):
        for item in values:
            field["array_item_types"].add(_kind(item))
            if isinstance(item, dict):
                for key, child in item.items():
                    visit(child, parts + (key,), True, seen)
            elif isinstance(item, list):
                array_children(item, parts, seen, field)

    for record in records if sample is None else islice(records, sample):
        count += 1
        seen = set()
        for key, value in record.items():
            visit(value, (key,), False, seen)

    result = []
    for field in fields.values():
        field["types"] = sorted(field["types"])
        field["array_item_types"] = sorted(field["array_item_types"])
        result.append(field)
    return {
        "schema_version": 1,
        "records_observed": count,
        "sample_limit": sample,
        "sample_only": sample is not None,
        "fields": result,
    }
