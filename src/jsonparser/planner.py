import re

from .errors import ParserError
from .models import Column, Plan, SamOptions
from .paths import pointer, segments
from .validation import schema_arrays, validate_plan_schema


def make_plan(schema: dict, selections: list[str], delimiter=",") -> Plan:
    """Expand selected objects and bind at most one array as the output row source."""
    if not isinstance(schema, dict):
        raise ParserError("Expected a schema object")
    if schema.get("schema_version") != 1 or not isinstance(schema.get("fields"), list):
        raise ParserError("Expected a version 1 schema from the inspect command")
    profiles = {}
    for field in schema["fields"]:
        if not isinstance(field, dict) or not isinstance(field.get("path"), str):
            raise ParserError("Invalid schema field")
        if not isinstance(field.get("types"), list) or not field["types"]:
            raise ParserError("Schema field must contain observed types")
        profiles[segments(field["path"])] = field

    selected = []
    used = set()

    def expand(parts):
        field = profiles.get(parts)
        if field is None:
            raise ParserError(f"Path was not observed in schema: {pointer(parts)!r}")
        if parts in used:
            return
        used.add(parts)
        selected.append(parts)
        if set(field["types"]).intersection({"array", "object"}):
            for child in profiles:
                if len(child) == len(parts) + 1 and child[:-1] == parts:
                    expand(child)

    for selection in selections:
        parts = segments(selection)
        if parts:
            expand(parts)
        else:
            for root in profiles:
                if len(root) == 1:
                    expand(root)

    # Include array ancestors even when only an element's leaf key was selected.
    arrays = schema_arrays(profiles, selected)
    row_parts = next(iter(arrays), None)
    columns = []
    used_names = set()
    for parts in selected:
        field = profiles[parts]
        kinds = set(field["types"]) - {"null"}
        children = [p for p in selected if len(p) == len(parts) + 1 and p[:-1] == parts]
        if "array" in kinds:
            if kinds - {"array"}:
                raise ParserError(f"Mixed container/scalar types at {field['path']}")
            item_types = set(field.get("array_item_types", [])) - {"null"}
            if "object" in item_types and item_types - {"object"}:
                raise ParserError(f"Mixed object/scalar array at {field['path']}")
            if "object" in item_types:
                if not children:
                    raise ParserError(f"No observed scalar fields under {field['path']}")
                continue
        elif "object" in kinds:
            if kinds - {"object"}:
                raise ParserError(f"Mixed object/scalar types at {field['path']}")
            if not children:
                raise ParserError(f"No observed scalar fields under {field['path']}")
            continue
        source = "record"
        relative = parts
        if row_parts is not None and parts[: len(row_parts)] == row_parts:
            source = "item"
            relative = parts[len(row_parts) :]
        base = re.sub(r"[\x00-\x1f\x7f]", "_", "_".join(parts))[:180] or "value"
        name = base
        suffix = 2
        while name in used_names:
            name = f"{base}_{suffix}"
            suffix += 1
        used_names.add(name)
        columns.append(Column(name=name, path=pointer(relative), source=source))
    if not columns:
        raise ParserError("Selection contains no output columns")
    plan = Plan(
        columns=columns,
        row_path=pointer(row_parts) if row_parts is not None else None,
        input_format=schema.get("input_format"),
        records_path=schema.get("records_path", ""),
        sam=SamOptions(delimiter=delimiter),
    )
    validate_plan_schema(schema, plan)
    return plan
