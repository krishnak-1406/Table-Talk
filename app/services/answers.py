from __future__ import annotations

from typing import Any


def _format_value(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def _describe_row(row: dict[str, Any]) -> str:
    return ", ".join(f"{key.replace('_', ' ')}: {_format_value(value)}" for key, value in row.items())


def make_answer(rows: list[dict[str, Any]], intent: str) -> str:
    if not rows:
        return "I couldn't find any rows matching those conditions."
    if intent == "count" and len(rows) == 1 and "count" in rows[0]:
        return f"There are {rows[0]['count']} matching records."
    if intent == "aggregate" and len(rows) == 1:
        if len(rows[0]) == 1:
            key, value = next(iter(rows[0].items()))
            return f"The result is {_format_value(value)} ({key.replace('_', ' ')})."
        return f"Here are the results: {_describe_row(rows[0])}."
    if intent == "extreme":
        return f"Here is the matching record: {_describe_row(rows[0])}."
    if intent == "grouped_extreme" and len(rows) == 1:
        return f"The top match is {_describe_row(rows[0])}."
    if intent == "grouped_aggregate":
        return f"Found {len(rows)} group{'s' if len(rows) != 1 else ''}."
    if intent == "percentage":
        return f"Calculated percentage distribution across {len(rows)} group{'s' if len(rows) != 1 else ''}."
    return f"I found {len(rows)} matching record{'s' if len(rows) != 1 else ''}."
