import pytest
import simplejson as json

from jsonparser.cli import main


@pytest.fixture
def job(tmp_path):
    folder = tmp_path / "job with spaces"
    folder.mkdir()
    source = folder / "orders.json"
    source.write_text(
        json.dumps(
            [
                {
                    "id": 101,
                    "customer": {"name": "김개발"},
                    "items": [{"sku": f"SKU-{i}", "quantity": i} for i in range(1, 7)],
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cfg = folder / "orders.cfg"
    content = """[JOB]
INFILE = orders.json
OUTFILE = results/orders.sam
MODE = extract
SELECT =
    /id
    /customer
    /items
OVERWRITE = false
LIMIT = 2
[SAM]
DELIMITER = |
"""
    cfg.write_text(content, encoding="utf-8-sig")
    return cfg, content, folder / "results/orders.sam"


def test_cfg_extract_resolves_paths_and_preserves_existing_output(
    job,
    tmp_path,
    monkeypatch,
    capsys,
):
    cfg, content, output = job
    monkeypatch.chdir(tmp_path)  # The working directory is deliberately different from the cfg.
    assert main(["-cfg", str(cfg)]) == 0
    expected = "".join(f"101|김개발|SKU-{i}|{i}\n" for i in range(1, 7)).encode()
    assert output.read_bytes() == expected
    output.write_bytes(b"existing output")
    assert main(["-cfg", str(cfg)]) == 2
    assert "Output already exists" in capsys.readouterr().err
    assert output.read_bytes() == b"existing output"
    cfg.write_text(content.replace("OVERWRITE = false", "OVERWRITE = true"), encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 0
    assert output.read_bytes() == expected


def test_cfg_preview_does_not_create_or_change_files(job, capsys):
    cfg, content, output = job
    cfg.write_text(content.replace("MODE = extract", "MODE = preview"), encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["columns"] == ["id", "customer_name", "items_sku", "items_quantity"]
    assert len(result["rows"]) == 2
    assert result["sam_preview"] == "101|김개발|SKU-1|1\n101|김개발|SKU-2|2\n"
    assert not output.parent.exists()
    output.parent.mkdir()
    output.write_bytes(b"existing output")
    assert main(["-cfg", str(cfg)]) == 0
    assert output.read_bytes() == b"existing output"


def test_cfg_inspect_needs_no_selection_and_can_print_or_save(job, capsys):
    cfg, _, output = job
    content = "[JOB]\nINFILE = orders.json\nMODE = inspect\n"
    cfg.write_text(content, encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert "/items/sku" in [field["path"] for field in schema["fields"]]
    assert not output.parent.exists()
    cfg.write_text(content + "OUTFILE = results/schema.json\n", encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 0
    assert json.loads((output.parent / "schema.json").read_text(encoding="utf-8")) == schema


def test_cfg_records_path_missing_and_percent_delimiter(job):
    cfg, _, output = job
    source = cfg.parent / "data.txt"
    source.write_bytes(b'{"payload":{"orders":[{"id":1,"x":null},{"id":2}]}}\n')
    content = """[JOB]
INFILE = data.txt
OUTFILE = results/orders.sam
INPUT_FORMAT = json
RECORDS_PATH = /payload/orders
SELECT =
    /id
    /x
MISSING = error
[SAM]
DELIMITER = %
"""
    cfg.write_text(content, encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 2
    assert not output.exists()
    cfg.write_text(content.replace("MISSING = error", "MISSING = null"), encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 0
    assert output.read_bytes() == b"1%\n2%\n"


def test_cfg_explicit_jsonl_format(job):
    cfg, _, output = job
    (cfg.parent / "data.txt").write_bytes(b'{"id":1}\n{"id":2}\n')
    cfg.write_text(
        "[JOB]\nINFILE=data.txt\nOUTFILE=results/orders.sam\nINPUT_FORMAT=jsonl\nSELECT=/id\n",
        encoding="utf-8",
    )
    assert main(["-cfg", str(cfg)]) == 0
    assert output.read_bytes() == b"1\n2\n"


@pytest.mark.parametrize("mode", ["extract", "preview"])
def test_cfg_rejects_multiple_arrays_before_creating_output(job, mode):
    cfg, content, output = job
    (cfg.parent / "orders.json").write_bytes(b'[{"id":1,"items":[1],"payments":[2]}]')
    cfg.write_text(
        content.replace("MODE = extract", f"MODE = {mode}").replace("/customer", "/payments"),
        encoding="utf-8",
    )
    assert main(["-cfg", str(cfg)]) == 2
    assert not output.parent.exists()


@pytest.mark.parametrize("target", ["orders.json", "orders.cfg"])
def test_cfg_cannot_overwrite_input_or_itself(job, target):
    cfg, content, _ = job
    protected = cfg.parent / target
    cfg.write_text(
        content.replace("results/orders.sam", target).replace(
            "OVERWRITE = false", "OVERWRITE = true"
        ),
        encoding="utf-8",
    )
    original = protected.read_bytes()
    assert main(["-cfg", str(cfg)]) == 2
    assert protected.read_bytes() == original


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("[SAM]\nDELIMITER=,\n", "[JOB]"),
        ("[JOB]\n", "INFILE"),
        ("[JOB]\nINFILE=orders.json\n", "OUTFILE"),
        ("[JOB]\nINFILE=orders.json\nOUTFILE=x.sam\n", "SELECT"),
        ("[JOB]\nINFILE=orders.json\nMODE=preivew\n", "mode"),
        ("[JOB]\nINFILE=orders.json\nMODE=inspect\nLIMIT=0\n", "limit"),
        ("[JOB]\nINFILE=orders.json\nMODE=inspect\nOVERWRITE=maybe\n", "boolean"),
        ("[JOB]\nINFILE=orders.json\nMODE=inspect\nOUTFIEL=x.sam\n", "OUTFIEL"),
        ("[DEFAULT]\nMODE=inspect\n[JOB]\nINFILE=orders.json\n", "DEFAULT"),
        ("[OTHER]\nX=1\n", "OTHER"),
        ("[JOB]\nINFILE=a\nINFILE=b\n", "Invalid CFG"),
        ("not an INI file", "Invalid CFG"),
    ],
)
def test_cfg_invalid_settings_are_user_facing_errors(job, content, message, capsys):
    cfg, _, output = job
    cfg.write_text(content, encoding="utf-8")
    assert main(["-cfg", str(cfg)]) == 2
    assert message in capsys.readouterr().err
    assert not output.exists()


def test_cfg_requires_cfg_extension_and_handles_missing_files(tmp_path, capsys):
    assert main(["-cfg", str(tmp_path / "job.json")]) == 2
    assert ".cfg file" in capsys.readouterr().err
    assert main(["-cfg", str(tmp_path / "missing.cfg")]) == 2
    assert "Error:" in capsys.readouterr().err


def test_cfg_cannot_mix_with_subcommand(job):
    cfg, _, _ = job
    with pytest.raises(SystemExit) as exc:
        main(["-cfg", str(cfg), "inspect", "unused.json"])
    assert exc.value.code == 2
