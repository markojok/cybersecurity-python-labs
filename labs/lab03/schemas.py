"""Pydantic models for requests and responses."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["new", "in_progress", "done"]


class CategoryCreate(BaseModel):
    """Payload for creating a category."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=2, max_length=40)


class CategoryRead(BaseModel):
    """Category returned by the API."""

    id: int
    name: str


class RecordCreate(BaseModel):
    """Payload for creating a record."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    code: str = Field(min_length=3, max_length=40)
    title: str = Field(min_length=3, max_length=120)
    category_id: int = Field(gt=0)
    value: int = Field(ge=0)
    status: Status


class RecordReplace(RecordCreate):
    """Payload for replacing all mutable fields of a record."""


class RecordRead(RecordCreate):
    """Record returned by the API."""

    id: int
    category_name: str
