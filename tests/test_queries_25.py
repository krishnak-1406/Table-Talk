from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import database


PEOPLE_ROWS = [
    {"First Name": "Alice", "Last Name": "Johnson", "Gender": "Female", "Country": "United States", "Age": 28, "Date": "2024-01-10"},
    {"First Name": "Aaron", "Last Name": "Smith", "Gender": "Male", "Country": "United States", "Age": 35, "Date": "2024-01-10"},
    {"First Name": "Bob", "Last Name": "Wilson", "Gender": "Male", "Country": "United States", "Age": 42, "Date": "2024-01-11"},
    {"First Name": "Claire", "Last Name": "Dubois", "Gender": "Female", "Country": "France", "Age": 34, "Date": "2024-01-11"},
    {"First Name": "Amelie", "Last Name": "Laurent", "Gender": "Female", "Country": "France", "Age": 45, "Date": "2024-01-12"},
    {"First Name": "Lucas", "Last Name": "Moreau", "Gender": "Male", "Country": "France", "Age": 29, "Date": "2024-01-12"},
    {"First Name": "Sophie", "Last Name": "Bernard", "Gender": "Female", "Country": "France", "Age": 45, "Date": "2024-01-13"},
    {"First Name": "Neha", "Last Name": "Patel", "Gender": "Female", "Country": "India", "Age": 24, "Date": "2024-01-13"},
    {"First Name": "Rohan", "Last Name": "Sharma", "Gender": "Male", "Country": "India", "Age": 26, "Date": "2024-01-14"},
    {"First Name": "Ananya", "Last Name": "Verma", "Gender": "Female", "Country": "India", "Age": 22, "Date": "2024-01-14"},
    {"First Name": "Emma", "Last Name": "Anderson", "Gender": "Female", "Country": "United Kingdom", "Age": 31, "Date": "2024-01-15"},
    {"First Name": "Liam", "Last Name": "Brown", "Gender": "Male", "Country": "United Kingdom", "Age": 38, "Date": "2024-01-15"},
]


@pytest.fixture()
def people_client(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "tabletalk.db")

    buf = io.BytesIO()
    pd.DataFrame(PEOPLE_ROWS).to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)

    client = TestClient(app)
    resp = client.post(
        "/api/upload",
        files={"file": ("people_sample.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 200, resp.text
    return client, resp.json()["dataset_id"]


def _ask(client: TestClient, dataset_id: str, question: str) -> dict:
    resp = client.post("/api/query", json={"dataset_id": dataset_id, "question": question})
    assert resp.status_code == 200, f"Question failed: {question!r} -> {resp.text}"
    return resp.json()


def test_level_1_basic_queries(people_client):
    client, dataset_id = people_client

    r1 = _ask(client, dataset_id, "Show all records from the dataset.")
    assert r1["row_count"] == 12

    r2 = _ask(client, dataset_id, "Show only the first 10 records.")
    assert r2["row_count"] == 10

    r3 = _ask(client, dataset_id, "Display the first name, last name, age, and country of all people.")
    assert r3["row_count"] == 12
    assert list(r3["rows"][0].keys()) == ["first_name", "last_name", "age", "country"]

    r4 = _ask(client, dataset_id, "Find all people who belong to the United States.")
    assert r4["row_count"] == 3
    assert all(row["country"] == "United States" for row in r4["rows"])

    r5 = _ask(client, dataset_id, "Find all female records.")
    assert r5["row_count"] == 7
    assert all(row["gender"] == "Female" for row in r5["rows"])

    r6 = _ask(client, dataset_id, "Find all people whose age is greater than 30.")
    assert r6["row_count"] == 7
    assert all(row["age"] > 30 for row in r6["rows"])

    r7 = _ask(client, dataset_id, "Find all people whose age is between 25 and 35.")
    assert r7["row_count"] == 6
    assert all(25 <= row["age"] <= 35 for row in r7["rows"])

    r8 = _ask(client, dataset_id, "Display all records sorted by age in ascending order.")
    ages = [row["age"] for row in r8["rows"]]
    assert ages == sorted(ages)


def test_level_2_aggregation_queries(people_client):
    client, dataset_id = people_client

    r9 = _ask(client, dataset_id, "Count the total number of records.")
    assert r9["rows"] == [{"count": 12}]

    r10 = _ask(client, dataset_id, "Count the number of male and female records.")
    counts_by_gender = {row["gender"]: row["count"] for row in r10["rows"]}
    assert counts_by_gender == {"Female": 7, "Male": 5}

    r11 = _ask(client, dataset_id, "How many people belong to each country?")
    counts_by_country = {row["country"]: row["count"] for row in r11["rows"]}
    assert counts_by_country == {"France": 4, "United States": 3, "India": 3, "United Kingdom": 2}

    r12 = _ask(client, dataset_id, "Find the average age of all people.")
    expected_avg = round(sum(row["Age"] for row in PEOPLE_ROWS) / len(PEOPLE_ROWS), 2)
    assert r12["rows"] == [{"avg_age": expected_avg}]

    r13 = _ask(client, dataset_id, "Find the maximum and minimum age.")
    assert r13["rows"] == [{"max_age": 45, "min_age": 22}]

    r14 = _ask(client, dataset_id, "Find the average age of people in each country.")
    avg_by_country = {row["country"]: row["avg_age"] for row in r14["rows"]}
    assert avg_by_country == {"France": 38.25, "United States": 35.0, "United Kingdom": 34.5, "India": 24.0}

    r15 = _ask(client, dataset_id, "Count how many people belong to each gender in each country.")
    pairs = {(row["country"], row["gender"]): row["count"] for row in r15["rows"]}
    assert pairs[("France", "Female")] == 3
    assert pairs[("France", "Male")] == 1
    assert pairs[("United States", "Male")] == 2


def test_level_3_intermediate_queries(people_client):
    client, dataset_id = people_client

    r16 = _ask(client, dataset_id, "Find the top 5 oldest people.")
    assert r16["row_count"] == 5
    assert [row["age"] for row in r16["rows"]] == [45, 45, 42, 38, 35]

    r17 = _ask(client, dataset_id, "Find the 10 youngest people.")
    assert r17["row_count"] == 10
    ages = [row["age"] for row in r17["rows"]]
    assert ages == sorted(ages)
    assert ages[0] == 22

    r18 = _ask(client, dataset_id, "Which country has the highest number of records?")
    assert r18["rows"] == [{"country": "France", "count": 4}]

    r19 = _ask(client, dataset_id, "Find all people whose first name starts with 'A'.")
    assert {row["first_name"] for row in r19["rows"]} == {"Alice", "Aaron", "Amelie", "Ananya"}

    r20 = _ask(client, dataset_id, "Find people whose last name contains 'son'.")
    assert {row["last_name"] for row in r20["rows"]} == {"Johnson", "Wilson", "Anderson"}

    r21 = _ask(client, dataset_id, "Find the number of people registered on each date.")
    counts_by_date = {row["date"]: row["count"] for row in r21["rows"]}
    assert counts_by_date == {
        "2024-01-10": 2,
        "2024-01-11": 2,
        "2024-01-12": 2,
        "2024-01-13": 2,
        "2024-01-14": 2,
        "2024-01-15": 2,
    }

    r22 = _ask(client, dataset_id, "Find all female people from France whose age is above 30.")
    assert r22["row_count"] == 3
    assert all(row["gender"] == "Female" and row["country"] == "France" and row["age"] > 30 for row in r22["rows"])


def test_level_4_advanced_queries(people_client):
    client, dataset_id = people_client

    r23 = _ask(client, dataset_id, "Find the country-wise gender distribution in percentage.")
    pct = {(row["country"], row["gender"]): row["percentage"] for row in r23["rows"]}
    assert pct[("France", "Female")] == 75.0
    assert pct[("France", "Male")] == 25.0
    assert pct[("United Kingdom", "Female")] == 50.0
    assert pct[("United Kingdom", "Male")] == 50.0

    r24 = _ask(client, dataset_id, "Find countries where the average age is greater than 30.")
    countries = {row["country"] for row in r24["rows"]}
    assert countries == {"France", "United States", "United Kingdom"}
    assert "India" not in countries

    r25 = _ask(client, dataset_id, "Find the second-highest age in the dataset.")
    # Highest age is 45 (twice), so second-highest distinct age is 42.
    assert list(r25["rows"][0].values()) == [42]
