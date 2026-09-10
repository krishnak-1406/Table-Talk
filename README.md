# TableTalk

TableTalk is a no-RAG, natural-language interface for tabular data. Upload a CSV/Excel file and ask analytical questions. The app turns the request into **validated, read-only SQL**, runs it against SQLite, and presents the answer plus the query.

## What works now

- CSV, XLSX, and XLS uploads (XLSX uses `openpyxl`; legacy XLS uses `xlrd`)
- Automatic column cleanup, type inference, preview, and SQLite import
- Natural-language baseline for filtering, counts, averages, sums, min/max, sorting, and top-N queries
- Strict SQL safety guard plus SQLite read-only authorizer
- Browser interface, generated-SQL transparency, and results table

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Model architecture

The current `RuleBasedTextToSQL` implementation in `app/services/text_to_sql.py` is a functional, transparent baseline. It is intentionally isolated behind `generator.generate(question, dataset)`.

To use your trained Text-to-SQL model, replace that class with an adapter that receives the question and the dataset schema and returns `GeneratedQuery(sql=..., intent=...)`. Do **not** remove `validate_read_only()` or the SQLite authorizer: a model must never be trusted to execute arbitrary SQL.

The training target should be question + schema -> SQL. Uploaded rows remain in SQLite; the model does not need to memorize them.

## Important MVP limitation

The included baseline is designed for common single-table queries. It is not a substitute for a trained or capable Text-to-SQL model on complex language, dates, aliases, or multi-table joins.
