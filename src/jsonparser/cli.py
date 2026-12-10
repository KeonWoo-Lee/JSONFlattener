import argparse
import sys
from io import StringIO
from itertools import islice
from pathlib import Path

import simplejson as json

from . import __version__
from .analyzer import inspect_records
from .cfg import load_cfg
from .engine import dumps, extract_rows
from .errors import ParserError
from .models import Plan
from .planner import make_plan
from .reader import detect_format, read_records
from .validation import validate_plan_schema
from .writer import atomic_text, export_file, write_rows


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def build_parser():
    parser = argparse.ArgumentParser(description="Discover JSON, select paths, export VARIABLE SAM")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("-cfg", type=Path, help="Run a complete job from one .cfg file")
    commands = parser.add_subparsers(dest="command")
    plan = commands.add_parser("plan", help="Turn schema selections into a reviewable output plan")
    plan.add_argument("schema", type=Path)
    plan.add_argument("--select", action="append", required=True, help="Key or object JSON Pointer")
    plan.add_argument("--delimiter", default=",")
    plan.add_argument("--output", "-o", type=Path)
    plan.add_argument("--overwrite", action="store_true")
    for name in ("inspect", "preview", "extract"):
        command = commands.add_parser(name)
        command.add_argument("input", type=Path)
        command.add_argument("--input-format", choices=("auto", "json", "jsonl"), default="auto")
        command.add_argument("--records-path", default=None, help="JSON Pointer to input records")
        if name == "inspect":
            command.add_argument(
                "--sample", type=positive, default=None, help="Omit for full discovery"
            )
            command.add_argument("--output", "-o", type=Path)
            command.add_argument("--overwrite", action="store_true")
            continue
        command.add_argument("--config", type=Path, required=True, help="Reviewed extraction plan")
        command.add_argument("--missing", choices=("null", "error"), default=None)
        if name == "preview":
            command.add_argument("--limit", type=positive, default=10)
        else:
            command.add_argument("--output", "-o", type=Path, required=True)
            command.add_argument("--overwrite", action="store_true")
    return parser


def load_json(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def save_json(value, path, overwrite=False):
    content = json.dumps(value, ensure_ascii=False, use_decimal=True, indent=2) + "\n"
    if path:
        atomic_text(path, lambda stream: stream.write(content), overwrite)
    else:
        print(content, end="")


def different_files(source, target):
    if target is not None and source.resolve() == target.resolve():
        raise ParserError("Input and output must be different files")


def preview_rows(rows, plan, limit):
    selected = list(islice(rows, limit))
    sam = StringIO()
    write_rows(selected, plan, sam)
    return {
        "columns": [c.name for c in plan.columns],
        "rows": selected,
        "sam_preview": sam.getvalue(),
        "sample_only": True,
    }


def run_cfg(path):
    job = load_cfg(path)
    # Preview never writes OUTFILE, even when the job contains an output path.
    output = job.outfile if job.mode != "preview" else None
    different_files(job.infile, output)
    different_files(path, output)
    if output is not None and output.exists() and not job.overwrite:
        raise ParserError(f"Output already exists: {output}; set OVERWRITE = true in the CFG")
    input_format = (
        detect_format(job.infile.name) if job.input_format == "auto" else job.input_format
    )
    with job.infile.open("rb") as stream:
        schema = inspect_records(read_records(stream, input_format, job.records_path))
        schema.update(records_path=job.records_path, input_format=input_format)
        if job.mode == "inspect":
            if output is not None:
                output.parent.mkdir(parents=True, exist_ok=True)
            save_json(schema, output, job.overwrite)
            return
        # Planning validates the entire observed structure before any output is staged.
        plan = make_plan(schema, job.selections, job.sam.delimiter)
        plan.missing = job.missing
        stream.seek(0)
        rows = extract_rows(read_records(stream, input_format, plan.records_path), plan)
        if job.mode == "preview":
            print(dumps(preview_rows(rows, plan, job.limit)))
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            count = export_file(rows, plan, output, job.overwrite)
            print(f"Wrote {count} SAM rows to {output}", file=sys.stderr)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cfg is not None and args.command is not None:
        parser.error("Use -cfg FILE by itself, without a subcommand")
    if args.cfg is None and args.command is None:
        parser.error("Provide -cfg FILE or a subcommand (inspect, plan, preview, extract)")
    try:
        if args.cfg is not None:
            run_cfg(args.cfg)
            return 0
        if args.command == "plan":
            different_files(args.schema, args.output)
            result = make_plan(load_json(args.schema), args.select, args.delimiter)
            save_json(result.model_dump(), args.output, args.overwrite)
            return 0
        input_format = (
            detect_format(args.input.name) if args.input_format == "auto" else args.input_format
        )
        if args.command == "inspect":
            different_files(args.input, args.output)
            with args.input.open("rb") as stream:
                result = inspect_records(
                    read_records(stream, input_format, args.records_path or ""), args.sample
                )
            result.update(records_path=args.records_path or "", input_format=input_format)
            save_json(result, args.output, args.overwrite)
        else:
            data = load_json(args.config)
            if not isinstance(data, dict):
                raise ParserError("Config must be a JSON object")
            if args.records_path is not None:
                data["records_path"] = args.records_path
            if args.missing is not None:
                data["missing"] = args.missing
            plan = Plan.model_validate(data)
            if args.input_format == "auto" and plan.input_format is not None:
                input_format = plan.input_format
            if args.command == "extract":
                different_files(args.input, args.output)
                different_files(args.config, args.output)
            with args.input.open("rb") as stream:
                # Inspect the entire file before previewing or staging any SAM output.
                current_schema = inspect_records(
                    read_records(stream, input_format, plan.records_path)
                )
                validate_plan_schema(current_schema, plan)
                stream.seek(0)
                rows = extract_rows(read_records(stream, input_format, plan.records_path), plan)
                if args.command == "preview":
                    print(dumps(preview_rows(rows, plan, args.limit)))
                else:
                    count = export_file(rows, plan, args.output, args.overwrite)
                    print(f"Wrote {count} SAM rows to {args.output}", file=sys.stderr)
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Cancelled", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
