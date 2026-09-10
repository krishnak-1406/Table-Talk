from __future__ import annotations

from pydantic import BaseModel, Field


class ColumnInfo(BaseModel):
    name: str
    type: str


class DatasetInfo(BaseModel):
    dataset_id: str
    table_name: str
    filename: str
    rows: int
    columns: list[ColumnInfo]
    preview: list[dict[str, object]]


class QueryRequest(BaseModel):
    dataset_id: str = Field(min_length=1)
    question: str = Field(min_length=3, max_length=1000)


class QueryResponse(BaseModel):
    question: str
    sql: str
    answer: str
    rows: list[dict[str, object]]
    row_count: int
