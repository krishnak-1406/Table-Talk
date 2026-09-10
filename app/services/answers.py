from __future__ import annotations

from typing import Any


def make_answer(rows: list[dict[str, Any]], intent: str) -> str:
    if not rows:
        return "I couldn't find any rows matching those conditions."
    if intent == "count":
        return f"There are {rows[0]['count']} matching records."
    if intent == "aggregate":
        key, value = next(iter(rows[0].items()))
        return f"The result is {value} ({key.replace('_', ' ')})."
    if intent == "extreme":
        details = ", ".join(f"{key.replace('_', ' ')}: {value}" for key, value in rows[0].items())
        return f"Here is the matching record: {details}."
    return f"I found {len(rows)} matching record{'s' if len(rows) != 1 else ''}."
