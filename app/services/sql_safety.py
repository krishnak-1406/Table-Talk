from __future__ import annotations

import re

MAX_LIMIT = 200
FORBIDDEN = re.compile(
    r"\b(?:insert|update|delete|drop|alter|truncate|create|replace|attach|detach|pragma|vacuum|reindex)\b",
    re.IGNORECASE,
)


class UnsafeSQLError(ValueError):
    pass


def validate_read_only(sql: str, expected_table: str) -> str:
    candidate = sql.strip()
    if not candidate:
        raise UnsafeSQLError("The query generator returned an empty query.")
    if ";" in candidate.rstrip(";") or "--" in candidate or "/*" in candidate:
        raise UnsafeSQLError("Only one SQL statement without comments is allowed.")
    candidate = candidate.rstrip(";").strip()
    if not re.match(r"^(select|with)\b", candidate, re.IGNORECASE):
        raise UnsafeSQLError("Only SELECT queries are allowed.")
    if FORBIDDEN.search(candidate):
        raise UnsafeSQLError("The query contains an operation that is not allowed.")
    if expected_table.lower() not in candidate.lower():
        raise UnsafeSQLError("The query does not use the active dataset.")

    limit_match = re.search(r"\blimit\s+(\d+)\b", candidate, re.IGNORECASE)
    if limit_match:
        if int(limit_match.group(1)) > MAX_LIMIT:
            candidate = candidate[: limit_match.start(1)] + str(MAX_LIMIT) + candidate[limit_match.end(1) :]
    else:
        candidate = f"{candidate} LIMIT {MAX_LIMIT}"
    return candidate
