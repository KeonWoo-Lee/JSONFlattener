from .errors import ParserError
from .models import Plan
from .paths import MISSING, pointer, segments

# A marker distinct from every JSON key, including keys literally named "[]".
ARRAY_ELEMENT = object()


def _display(parts):
    return pointer(tuple("[array element]" if p is ARRAY_ELEMENT else p for p in parts))


def require_single_array(arrays):
    if len(arrays) > 1:
        paths = ", ".join(sorted(_display(p) for p in arrays))
        raise ParserError(
            f"Multiple selected array paths: {paths}. "
            "Only one array may produce rows; Cartesian products and nested arrays are rejected."
        )


def selected_paths(plan: Plan):
    row = segments(plan.row_path) if plan.row_path is not None else ()
    paths = [row] if plan.row_path is not None else []
    paths.extend(
        (row if column.source == "item" else ()) + segments(column.path) for column in plan.columns
    )
    return paths


def schema_arrays(profiles, paths):
    arrays = set()
    for parts, field in profiles.items():
        if "array" not in field["types"]:
            continue
        if any(path[: len(parts)] == parts for path in paths):
            arrays.add(parts)
            # Anonymous arrays, e.g. [[1, 2]], add a second expansion level.
            if "array" in field.get("array_item_types", []):
                arrays.add(parts + (ARRAY_ELEMENT,))
    require_single_array(arrays)
    return arrays


def _check_binding(arrays, plan):
    if not arrays:
        return
    if plan.row_path is None:
        raise ParserError("Selected array requires row_path; generate a new plan from the schema")
    expected = segments(plan.row_path)
    if arrays != {expected}:
        raise ParserError(f"Selected array does not match row_path {plan.row_path!r}")


def validate_plan_schema(schema, plan: Plan):
    """Preflight a plan against a full-file profile before opening an output file."""
    profiles = {segments(f["path"]): f for f in schema["fields"]}
    arrays = schema_arrays(profiles, selected_paths(plan))
    _check_binding(arrays, plan)
    row = segments(plan.row_path) if plan.row_path is not None else None
    if row in profiles and set(profiles[row]["types"]) - {"array", "null"}:
        raise ParserError(f"row_path {plan.row_path!r} must select an array")
    for column in plan.columns:
        parts = (row if column.source == "item" else ()) + segments(column.path)
        field = profiles.get(parts)
        if field is None:
            continue
        kinds = (
            field["array_item_types"]
            if column.source == "item" and parts == row
            else field["types"]
        )
        if set(kinds).intersection({"array", "object"}):
            raise ParserError(
                f"Column {column.name!r} is not scalar; generate a new field selection"
            )


def validate_record(record, plan: Plan):
    """Guard direct engine calls and changes to input after the CLI preflight."""
    arrays = set()

    def visit(value, parts, location):
        if isinstance(value, list):
            arrays.add(location)
            require_single_array(arrays)
            for item in value:
                child = location + (ARRAY_ELEMENT,) if isinstance(item, list) else location
                visit(item, parts, child)
        elif parts and isinstance(value, dict):
            visit(value.get(parts[0], MISSING), parts[1:], location + (parts[0],))

    for path in selected_paths(plan):
        visit(record, path, ())
    _check_binding(arrays, plan)
