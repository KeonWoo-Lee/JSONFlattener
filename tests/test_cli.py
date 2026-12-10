from pathlib import Path

import simplejson as json

from jsonparser.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_complete_schema_selection_sam_flow(tmp_path, capsys):
    source = ROOT / "examples/orders.json"
    schema = tmp_path / "schema.json"
    plan = tmp_path / "plan.json"
    output = tmp_path / "orders.sam"
    assert main(["inspect", str(source), "-o", str(schema)]) == 0
    assert (
        main(["plan", str(schema), "--select", "/id", "--select", "/customer", "-o", str(plan)])
        == 0
    )
    assert main(["preview", str(source), "--config", str(plan)]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["columns"] == ["id", "customer_name", "customer_city"]
    assert main(["extract", str(source), "--config", str(plan), "-o", str(output)]) == 0
    assert output.read_bytes() == "101,김개발,서울\n102,이데이터,\n103,박리눅스,\n".encode()


def test_input_output_collision_does_not_destroy_input(tmp_path, capsys):
    source = tmp_path / "source.json"
    source.write_bytes(b'[{"x":1}]')
    assert main(["inspect", str(source), "-o", str(source), "--overwrite"]) == 2
    assert source.read_bytes() == b'[{"x":1}]'
    assert "different files" in capsys.readouterr().err


def test_plan_output_collision_does_not_destroy_config(tmp_path):
    source = tmp_path / "source.json"
    source.write_bytes(b'[{"x":1}]')
    config = tmp_path / "config.json"
    config.write_text('{"columns":[{"name":"x","path":"/x"}]}', encoding="utf-8")
    original = config.read_bytes()
    assert (
        main(["extract", str(source), "--config", str(config), "-o", str(config), "--overwrite"])
        == 2
    )
    assert config.read_bytes() == original


def test_bad_selection_is_user_facing_error(tmp_path, capsys):
    schema = tmp_path / "schema.json"
    assert main(["inspect", str(ROOT / "examples/orders.json"), "-o", str(schema)]) == 0
    assert main(["plan", str(schema), "--select", "/items", "--select", "/tags"]) == 2
    assert "Multiple selected array paths" in capsys.readouterr().err


def test_conflicting_plan_is_not_saved(tmp_path):
    schema = tmp_path / "schema.json"
    plan = tmp_path / "plan.json"
    plan.write_bytes(b"original plan")
    assert main(["inspect", str(ROOT / "examples/orders.json"), "-o", str(schema)]) == 0
    assert (
        main(
            [
                "plan",
                str(schema),
                "--select",
                "/items",
                "--select",
                "/tags",
                "-o",
                str(plan),
                "--overwrite",
            ]
        )
        == 2
    )
    assert plan.read_bytes() == b"original plan"


def test_six_product_end_to_end_flow(tmp_path):
    source = tmp_path / "six-products.json"
    source.write_text(json.dumps([{"id": 101, "items": [
        {"sku": f"SKU-{i}", "quantity": i} for i in range(1, 7)
    ]}]), encoding="utf-8")
    schema = tmp_path / "schema.json"
    plan = tmp_path / "plan.json"
    output = tmp_path / "output.sam"
    assert main(["inspect", str(source), "-o", str(schema)]) == 0
    assert (
        main(["plan", str(schema), "--select", "/id", "--select", "/items", "-o", str(plan)]) == 0
    )
    assert main(["extract", str(source), "--config", str(plan), "-o", str(output)]) == 0
    assert output.read_bytes() == "".join(f"101,SKU-{i},{i}\n" for i in range(1, 7)).encode()


def test_full_preflight_catches_second_array_missed_by_sample_before_writer(tmp_path, monkeypatch):
    source = tmp_path / "source.json"
    source.write_text('[{"items":[{"sku":"A"}]},{"items":[{"sku":["B","C"]}]}]', encoding="utf-8")
    schema = tmp_path / "schema.json"
    plan = tmp_path / "plan.json"
    output = tmp_path / "result.sam"
    assert main(["inspect", str(source), "--sample", "1", "-o", str(schema)]) == 0
    assert main(["plan", str(schema), "--select", "/items/sku", "-o", str(plan)]) == 0

    def unexpected_writer(*args, **kwargs):
        raise AssertionError("Writer must not open for an invalid array selection")

    monkeypatch.setattr("jsonparser.cli.export_file", unexpected_writer)
    assert main(["extract", str(source), "--config", str(plan), "-o", str(output)]) == 2
    assert not output.exists()
    assert main(["preview", str(source), "--config", str(plan), "--limit", "1"]) == 2


def test_handwritten_conflict_is_rejected_before_writer_and_keeps_output(tmp_path, monkeypatch):
    source = tmp_path / "source.json"
    source.write_text('[{"items":[{"sku":"A"}],"payments":[1,2]}]', encoding="utf-8")
    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps(
            {
                "row_path": "/items",
                "columns": [
                    {"name": "sku", "path": "/sku", "source": "item"},
                    {"name": "payment", "path": "/payments/0"},
                ],
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "result.sam"
    output.write_bytes(b"original output")

    def unexpected_writer(*args, **kwargs):
        raise AssertionError("Writer must not open for an invalid array selection")

    monkeypatch.setattr("jsonparser.cli.export_file", unexpected_writer)
    assert (
        main(["extract", str(source), "--config", str(plan), "-o", str(output), "--overwrite"]) == 2
    )
    assert output.read_bytes() == b"original output"


def test_explicit_input_format_survives_schema_and_plan(tmp_path):
    source = tmp_path / "data.txt"
    source.write_bytes(b'{"x":1}\n{"x":2}\n')
    schema = tmp_path / "schema.json"
    plan = tmp_path / "plan.json"
    output = tmp_path / "result.sam"
    assert main(["inspect", str(source), "--input-format", "jsonl", "-o", str(schema)]) == 0
    assert main(["plan", str(schema), "--select", "/x", "-o", str(plan)]) == 0
    assert main(["extract", str(source), "--config", str(plan), "-o", str(output)]) == 0
    assert output.read_bytes() == b"1\n2\n"
