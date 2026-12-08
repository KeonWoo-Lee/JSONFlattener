from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .paths import segments


class Column(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: Annotated[str, Field(min_length=1, max_length=200)]
    path: str
    source: Literal["record", "item"] = "record"

    @model_validator(mode="after")
    def validate_column(self):
        segments(self.path)
        if any(ord(c) < 32 for c in self.name):
            raise ValueError("Column names cannot contain control characters")
        return self


class SamOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    record_type: Literal["VARIABLE"] = "VARIABLE"
    delimiter: Annotated[str, Field(min_length=1, max_length=18)] = ","

    @model_validator(mode="after")
    def validate_delimiter(self):
        if any(c in self.delimiter for c in "\x00\r\n"):
            raise ValueError("SAM delimiter cannot contain NUL, CR or LF")
        return self


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    columns: Annotated[list[Column], Field(min_length=1, max_length=500)]
    input_format: Literal["json", "jsonl"] | None = None
    records_path: str = ""
    row_path: str | None = None
    missing: Literal["null", "error"] = "null"
    sam: SamOptions = Field(default_factory=SamOptions)

    @model_validator(mode="after")
    def validate_plan(self):
        segments(self.records_path)
        if self.row_path is not None:
            segments(self.row_path)
            if not self.row_path:
                raise ValueError("row_path must select an array below the input record")
            row_parts = segments(self.row_path)
            for column in self.columns:
                parts = segments(column.path)
                if column.source == "record" and parts[: len(row_parts)] == row_parts:
                    raise ValueError("Columns inside row_path must use source=item")
        names = [c.name for c in self.columns]
        if len(set(names)) != len(names):
            raise ValueError("Output column names must be unique")
        if self.row_path is None and any(c.source == "item" for c in self.columns):
            raise ValueError("source=item requires row_path")
        return self
