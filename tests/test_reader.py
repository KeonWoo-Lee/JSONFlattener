from decimal import Decimal
from io import BytesIO

import pytest

from jsonparser.errors import ParserError
from jsonparser.reader import read_records


@pytest.mark.parametrize(
    "document, expected",
    [
        (b'[{"id":1},{"id":2}]', [{"id": 1}, {"id": 2}]),
        (b'{"id":1}', [{"id": 1}]),
        (b"[]", []),
        (b'\xef\xbb\xbf[{"id":1}]', [{"id": 1}]),
    ],
)
def test_record_boundaries(document, expected):
    assert list(read_records(BytesIO(document))) == expected


def test_select_envelope_and_skip_siblings():
    document = b'{"ignored":[1,2],"a.b":{"x/y":[{"id":1}]},"tail":true}'
    assert list(read_records(BytesIO(document), records_path="/a.b/x~1y")) == [{"id": 1}]


def test_envelope_array_index():
    document = b'{"pages":[{"rows":[{"id":1}]},{"rows":[{"id":2}]}]}'
    assert list(read_records(BytesIO(document), records_path="/pages/1/rows")) == [{"id": 2}]


def test_large_numbers_remain_precise():
    record = next(read_records(BytesIO(b'{"n":12345.67890123456789,"big":123456789012345678901}')))
    assert record["n"] == Decimal("12345.67890123456789")
    assert record["big"] == 123456789012345678901


@pytest.mark.parametrize(
    "document",
    [
        b"",
        b"[1]",
        b"null",
        b"[[{}]]",
        b'[{"id":1},]',
        b'[{"id":1}',
        b"{} {}",
        b'{"id":NaN}',
        b'{"id":Infinity}',
        b'{"id":"\xff"}',
    ],
)
def test_bad_documents_fail(document):
    with pytest.raises(ParserError):
        list(read_records(BytesIO(document)))


def test_missing_envelope_fails():
    with pytest.raises(ParserError, match="not found"):
        list(read_records(BytesIO(b'{"a":[]}'), records_path="/b"))


def test_invalid_unselected_tail_is_still_validated():
    with pytest.raises(ParserError):
        list(read_records(BytesIO(b'{"rows":[{}],"tail":invalid}'), records_path="/rows"))


def test_jsonl_blank_lines_bom_and_line_error():
    stream = BytesIO(b'\xef\xbb\xbf{"id":1}\n\n{"id":2}\n')
    assert list(read_records(stream, "jsonl")) == [{"id": 1}, {"id": 2}]
    with pytest.raises(ParserError, match="line 3"):
        list(read_records(BytesIO(b"{}\n\ninvalid\n"), "jsonl"))


def test_jsonl_disallows_envelope():
    with pytest.raises(ParserError, match="records_path"):
        list(read_records(BytesIO(b"{}\n"), "jsonl", "/a"))
