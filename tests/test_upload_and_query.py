from __future__ import annotations

import errno
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services import database


def test_resolve_data_dir_uses_temp_on_vercel(monkeypatch):
    monkeypatch.delenv("TABLETALK_DATA_DIR", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    assert database._resolve_data_dir() == Path(tempfile.gettempdir()) / "tabletalk"


def test_resolve_data_dir_falls_back_when_local_dir_is_read_only(monkeypatch):
    monkeypatch.delenv("TABLETALK_DATA_DIR", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)

    def raise_rofs(self, *args, **kwargs):
        raise OSError(errno.EROFS, "Read-only file system", str(self))

    monkeypatch.setattr(Path, "mkdir", raise_rofs)
    assert database._resolve_data_dir() == Path(tempfile.gettempdir()) / "tabletalk"


def test_resolve_data_dir_respects_env_override(monkeypatch, tmp_path):
    custom = tmp_path / "custom_data"
    monkeypatch.setenv("TABLETALK_DATA_DIR", str(custom))
    assert database._resolve_data_dir() == custom


def test_upload_and_query_sample_excel(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "tabletalk.db")

    sample_path = Path(__file__).resolve().parent.parent / "outputs" / "tabletalk-sample-20260909" / "tabletalk_employee_sample.xlsx"
    client = TestClient(app)

    with sample_path.open("rb") as handle:
        upload = client.post(
            "/api/upload",
            files={"file": (sample_path.name, handle, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )

    assert upload.status_code == 200, upload.text
    payload = upload.json()
    assert payload["filename"] == sample_path.name
    assert payload["rows"] == 12
    assert len(payload["columns"]) == 9

    query = client.post(
        "/api/query",
        json={"dataset_id": payload["dataset_id"], "question": "How many records are in Delhi?"},
    )
    assert query.status_code == 200, query.text
    result = query.json()
    assert result["row_count"] == 1
    assert "matching records" in result["answer"]

    for question in (
        "Average salary by department",
        "Top 3 by sales",
        "Which department has the highest average salary?",
        "Find departments where the average salary is greater than 60000",
        "Find the second-highest salary",
    ):
        resp = client.post("/api/query", json={"dataset_id": payload["dataset_id"], "question": question})
        assert resp.status_code == 200, f"{question!r} -> {resp.text}"
        assert resp.json()["row_count"] >= 1
