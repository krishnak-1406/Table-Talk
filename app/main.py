from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.models import DatasetInfo, QueryRequest, QueryResponse
from app.services.answers import make_answer
from app.services.database import DatasetNotFoundError, get_dataset, import_dataset, query_read_only
from app.services.sql_safety import UnsafeSQLError, validate_read_only
from app.services.text_to_sql import QueryUnderstandingError, generator

app = FastAPI(title="TableTalk", version="0.1.0")
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/upload", response_model=DatasetInfo)
async def upload_dataset(file: UploadFile = File(...)) -> DatasetInfo:
    if not file.filename:
        raise HTTPException(400, "Choose a CSV or Excel file first.")
    try:
        return import_dataset(file.filename, await file.read())
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except Exception as error:
        # Keep API errors JSON-shaped so the browser can show a useful message.
        raise HTTPException(400, f"Unable to read this spreadsheet: {error}") from error


@app.get("/api/datasets/{dataset_id}", response_model=DatasetInfo)
def dataset(dataset_id: str) -> DatasetInfo:
    try:
        return get_dataset(dataset_id)
    except DatasetNotFoundError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/query", response_model=QueryResponse)
def ask(request: QueryRequest) -> QueryResponse:
    try:
        active_dataset = get_dataset(request.dataset_id)
        generated = generator.generate(request.question, active_dataset)
        sql = validate_read_only(generated.sql, active_dataset.table_name)
        rows = query_read_only(sql)
        return QueryResponse(
            question=request.question,
            sql=sql,
            answer=make_answer(rows, generated.intent),
            rows=rows,
            row_count=len(rows),
        )
    except DatasetNotFoundError as error:
        raise HTTPException(404, str(error)) from error
    except (QueryUnderstandingError, UnsafeSQLError) as error:
        raise HTTPException(422, str(error)) from error
    except Exception as error:
        raise HTTPException(422, f"I couldn't answer that with this dataset: {error}") from error
