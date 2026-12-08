from collections.abc import Iterable, Iterator
from typing import Any

import simplejson as json

from .errors import ParserError
from .models import Plan
from .paths import MISSING, resolve, segments
from .validation import validate_record


def dumps(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, use_decimal=True, allow_nan=False, separators=(",", ":")
    )


def scalar_text(value: Any) -> str:
    if value is None or value is MISSING:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        raise ParserError("Container value is not a scalar; select its fields in a new plan")
    return dumps(value)


def extract_rows(records: Iterable[dict], plan: Plan) -> Iterator[dict[str, Any]]:
    compiled = [(column, segments(column.path)) for column in plan.columns]
    row_parts = segments(plan.row_path) if plan.row_path is not None else None
    for number, record in enumerate(records, 1):
        try:
            validate_record(record, plan)
            items = [record] if row_parts is None else resolve(record, row_parts)
            if items is MISSING or items is None:
                if plan.missing == "error":
                    raise ParserError(f"Missing row_path {plan.row_path!r}")
                continue
            if not isinstance(items, list):
                raise ParserError("row_path must select an array")
            for item in items:
                row = {}
                for column, parts in compiled:
                    base = record if column.source == "record" else item
                    try:
                        value = resolve(base, parts)
                        if value is MISSING:
                            if plan.missing == "error":
                                raise ParserError("Missing value")
                            value = None
                        if isinstance(value, (dict, list)):
                            raise ParserError("Container value is not a scalar; select its fields")
                        row[column.name] = value
                    except ParserError as exc:
                        raise ParserError(f"Column {column.name!r} ({column.path}): {exc}") from exc
                yield row
        except ParserError as exc:
            raise ParserError(f"Record {number}: {exc}") from exc
