from decimal import Decimal
from io import BytesIO, StringIO

import pytest

from jsonparser.engine import extract_rows
from jsonparser.errors import ParserError
from jsonparser.models import Column, Plan
from jsonparser.reader import read_records
from jsonparser.writer import export_file, sam_line, write_rows


@pytest.mark.parametrize(
    "fields, delimiter, expected",
    [
        (["서울", "", "true"], ",", "서울,,true\n"),
        (["a\nb\rc\\d", "x"], ",", "a\\nb\\rc\\\\d,x\n"),
        (["a", "b"], "||", "a||b\n"),
        (["", ""], "aa", "aa\n"),
        (["x", "a"], "aa", "xaaa\n"),
        (["a,b", '"c"'], "\t", 'a,b\t"c"\n'),
    ],
)
def test_sam_lines_follow_reference_rules(fields, delimiter, expected):
    assert sam_line(fields, delimiter) == expected


@pytest.mark.parametrize(
    "fields, delimiter",
    [
        (["a,b"], ","),
        (["first", "a,b"], ","),
        (["xa", "b"], "aa"),
        (["ab", "c"], "aba"),
        (["x\ny"], "\\n"),
    ],
)
def test_delimiter_and_boundary_overlap_rejected(fields, delimiter):
    with pytest.raises(ParserError, match="SAM delimiter"):
        sam_line(fields, delimiter)


def test_writer_has_no_header_and_preserves_decimal():
    plan = Plan(columns=[Column(name="number", path="/n"), Column(name="flag", path="/flag")])
    stream = StringIO()
    count = write_rows(
        extract_rows([{"n": Decimal("1.1234567890123456789"), "flag": False}], plan), plan, stream
    )
    assert count == 1
    assert stream.getvalue() == "1.1234567890123456789,false\n"


def test_failed_conversion_preserves_existing_output_and_removes_temporary(tmp_path):
    destination = tmp_path / "output.sam"
    destination.write_bytes(b"original\n")
    plan = Plan(columns=[Column(name="x", path="/x")])
    rows = extract_rows(read_records(BytesIO(b'[{"x":1},{"x":2},]')), plan)
    with pytest.raises(ParserError):
        export_file(rows, plan, destination, overwrite=True)
    assert destination.read_bytes() == b"original\n"
    assert not list(tmp_path.glob(".jsonparser-*"))


def test_delimiter_error_does_not_publish_partial_file(tmp_path):
    destination = tmp_path / "output.sam"
    plan = Plan(columns=[Column(name="x", path="/x")])
    with pytest.raises(ParserError, match="Output row 2"):
        export_file(extract_rows([{"x": "ok"}, {"x": "bad,value"}], plan), plan, destination)
    assert not destination.exists()
    assert not list(tmp_path.glob(".jsonparser-*"))


def test_existing_output_refused_and_successful_overwrite(tmp_path):
    destination = tmp_path / "output.sam"
    destination.write_bytes(b"old")
    plan = Plan(columns=[Column(name="x", path="/x")])
    with pytest.raises(ParserError, match="already exists"):
        export_file([{"x": "new"}], plan, destination)
    assert export_file([{"x": "new"}], plan, destination, overwrite=True) == 1
    assert destination.read_bytes() == b"new\n"


def test_concurrent_destination_is_not_overwritten(tmp_path):
    destination = tmp_path / "output.sam"
    plan = Plan(columns=[Column(name="x", path="/x")])

    def rows():
        destination.write_bytes(b"another process")
        yield {"x": "ours"}

    with pytest.raises(FileExistsError):
        export_file(rows(), plan, destination)
    assert destination.read_bytes() == b"another process"
    assert not list(tmp_path.glob(".jsonparser-*"))
