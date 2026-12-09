from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from pathlib import Path
from uuid import uuid4

import pandas as pd

from app.models import ColumnInfo, DatasetInfo


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / f".write_check_{uuid4().hex}"
        probe.touch()
        probe.unlink()
        return True
    except OSError:
        return False


def _resolve_data_dir() -> Path:
    configured = os.environ.get("TABLETALK_DATA_DIR", "").strip()
    if configured:
        return Path(configured)
    if os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return Path(tempfile.gettempdir()) / "tabletalk"
    local_dir = Path("data")
    if _is_writable_dir(local_dir):
        return local_dir
    return Path(tempfile.gettempdir()) / "tabletalk"


DATA_DIR = _resolve_data_dir()
DATABASE_PATH = DATA_DIR / "tabletalk.db"
TABLE_PREFIX = "dataset_"


class DatasetNotFoundError(ValueError):
    pass


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _clean_identifier(value: str, fallback: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]", "_", value.strip().lower())
    value = re.sub(r"_+", "_", value).strip("_")
    if not value:
        return fallback
    if value[0].isdigit():
        value = f"_{value}"
    return value[:48]


def connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS datasets (
            dataset_id TEXT PRIMARY KEY,
            table_name TEXT NOT NULL UNIQUE,
            filename TEXT NOT NULL,
            row_count INTEGER NOT NULL
        )"""
    )
    return conn


def load_dataframe(filename: str, contents: bytes) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    import io

    stream = io.BytesIO(contents)
    # Browser uploads can have misleading names (for example `ford.csv.xls`).
    # Treat plain UTF-8 delimited text as CSV before considering its suffix.
    sample = contents[:4096]
    try:
        text_sample = sample.decode("utf-8-sig")
    except UnicodeDecodeError:
        text_sample = ""
    if suffix == ".csv" or ("\n" in text_sample and "," in text_sample.split("\n", 1)[0]):
        return pd.read_csv(stream)
    if suffix == ".xlsx":
        # UploadFile gives us bytes rather than a filename pandas can inspect,
        # so select the format-specific reader explicitly.
        return pd.read_excel(stream, engine="openpyxl")
    if suffix == ".xls":
        return pd.read_excel(stream, engine="xlrd")
    raise ValueError("This file is not a readable CSV, XLSX, or XLS spreadsheet.")


def import_dataset(filename: str, contents: bytes) -> DatasetInfo:
    dataframe = load_dataframe(filename, contents)
    if dataframe.empty:
        raise ValueError("The uploaded file has no data rows.")
    if len(dataframe.columns) == 0:
        raise ValueError("The uploaded file has no columns.")

    original_columns = list(dataframe.columns)
    renamed: list[str] = []
    used: set[str] = set()
    for index, column in enumerate(original_columns, start=1):
        candidate = _clean_identifier(str(column), f"column_{index}")
        base = candidate
        number = 2
        while candidate in used:
            candidate = f"{base}_{number}"
            number += 1
        used.add(candidate)
        renamed.append(candidate)
    dataframe.columns = renamed
    dataframe = dataframe.where(pd.notna(dataframe), None)

    dataset_id = uuid4().hex
    table_name = f"{TABLE_PREFIX}{_clean_identifier(Path(filename).stem, 'data')}_{dataset_id[:8]}"
    with connection() as conn:
        dataframe.to_sql(table_name, conn, if_exists="fail", index=False)
        conn.execute(
            "INSERT INTO datasets (dataset_id, table_name, filename, row_count) VALUES (?, ?, ?, ?)",
            (dataset_id, table_name, filename, len(dataframe)),
        )
    return get_dataset(dataset_id)


def get_dataset(dataset_id: str) -> DatasetInfo:
    with connection() as conn:
        record = conn.execute(
            "SELECT dataset_id, table_name, filename, row_count FROM datasets WHERE dataset_id = ?", (dataset_id,)
        ).fetchone()
        if record is None:
            raise DatasetNotFoundError("Dataset not found. Upload the file again and try your question.")
        table_name = record["table_name"]
        columns = [
            ColumnInfo(name=row["name"], type=row["type"] or "TEXT")
            for row in conn.execute(f"PRAGMA table_info({_quote(table_name)})")
        ]
        preview = [dict(row) for row in conn.execute(f"SELECT * FROM {_quote(table_name)} LIMIT 8")]
    return DatasetInfo(
        dataset_id=record["dataset_id"],
        table_name=record["table_name"],
        filename=record["filename"],
        rows=record["row_count"],
        columns=columns,
        preview=preview,
    )


def distinct_values(table_name: str, column: str, limit: int = 500) -> list[str]:
    with connection() as conn:
        values = conn.execute(
            f"SELECT DISTINCT {_quote(column)} FROM {_quote(table_name)} "
            f"WHERE {_quote(column)} IS NOT NULL LIMIT ?",
            (limit,),
        ).fetchall()
    return [str(value[0]) for value in values if value[0] is not None]


def query_read_only(sql: str) -> list[dict[str, object]]:
    with connection() as conn:
        # SQLite's authorizer is a second enforcement layer even if validation regresses.
        def authorizer(action, arg1, arg2, _database, _source):
            denied = {
                sqlite3.SQLITE_INSERT,
                sqlite3.SQLITE_UPDATE,
                sqlite3.SQLITE_DELETE,
                sqlite3.SQLITE_ALTER_TABLE,
                sqlite3.SQLITE_DROP_TABLE,
                sqlite3.SQLITE_DROP_INDEX,
                sqlite3.SQLITE_DROP_VIEW,
                sqlite3.SQLITE_CREATE_TABLE,
                sqlite3.SQLITE_CREATE_INDEX,
                sqlite3.SQLITE_CREATE_VIEW,
                sqlite3.SQLITE_ATTACH,
                sqlite3.SQLITE_DETACH,
            }
            return sqlite3.SQLITE_DENY if action in denied else sqlite3.SQLITE_OK

        conn.set_authorizer(authorizer)
        result = conn.execute(sql).fetchall()
    return [dict(row) for row in result]
