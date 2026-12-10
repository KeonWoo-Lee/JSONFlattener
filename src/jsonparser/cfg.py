"""Read a complete execution job from a UTF-8 INI-style .cfg file."""

from configparser import ConfigParser
from configparser import Error as ConfigError
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .errors import ParserError
from .models import SamOptions
from .paths import segments


class JobConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    infile: Path
    outfile: Path | None = None
    mode: Literal["extract", "preview", "inspect"] = "extract"
    selections: list[str] = Field(default_factory=list)
    input_format: Literal["auto", "json", "jsonl"] = "auto"
    records_path: str = ""
    missing: Literal["null", "error"] = "null"
    overwrite: bool = False
    limit: Annotated[int, Field(ge=1)] = 10
    sam: SamOptions = Field(default_factory=SamOptions)

    @model_validator(mode="after")
    def validate_job(self):
        segments(self.records_path)
        for selection in self.selections:
            segments(selection)
        if self.mode == "extract" and self.outfile is None:
            raise ValueError("OUTFILE is required for MODE=extract")
        if self.mode != "inspect" and not self.selections:
            raise ValueError("SELECT is required for MODE=extract or preview")
        return self


def load_cfg(path: Path) -> JobConfig:
    """Resolve file paths relative to the cfg, without expanding or executing values."""
    if path.suffix.lower() != ".cfg":
        raise ParserError("-cfg requires a .cfg file (UTF-8 INI format)")
    parser = ConfigParser(interpolation=None)
    try:
        with path.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
        if parser.defaults():
            raise ParserError("CFG [DEFAULT] values are not supported; use [JOB] or [SAM]")
        allowed = {
            "JOB": {
                "infile",
                "outfile",
                "mode",
                "select",
                "input_format",
                "records_path",
                "missing",
                "overwrite",
                "limit",
            },
            "SAM": {"delimiter", "record_type"},
        }
        for section in parser.sections():
            if section not in allowed:
                raise ParserError(f"Unknown CFG section [{section}]; use [JOB] or [SAM]")
            for key in parser[section]:
                if key not in allowed[section]:
                    raise ParserError(f"Unknown CFG option [{section}] {key.upper()}")
        if "JOB" not in parser:
            raise ParserError("CFG requires a [JOB] section")
        job = parser["JOB"]
        if not job.get("infile", "").strip():
            raise ParserError("CFG [JOB] INFILE is required")

        def file_path(value):
            if not value:
                return None
            return (path.resolve().parent / value).resolve()

        sam = dict(parser["SAM"]) if "SAM" in parser else {}
        return JobConfig(
            infile=file_path(job["infile"]),
            outfile=file_path(job.get("outfile", "")),
            mode=job.get("mode", "extract"),
            selections=[
                line.strip() for line in job.get("select", "").splitlines() if line.strip()
            ],
            input_format=job.get("input_format", "auto"),
            records_path=job.get("records_path", ""),
            missing=job.get("missing", "null"),
            overwrite=job.getboolean("overwrite", fallback=False),
            limit=job.getint("limit", fallback=10),
            sam=SamOptions.model_validate(sam),
        )
    except (ConfigError, ValueError) as exc:
        raise ParserError(f"Invalid CFG {path}: {exc}") from exc
