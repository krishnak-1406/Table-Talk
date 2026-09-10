from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import DatasetInfo
from app.services.database import distinct_values


class QueryUnderstandingError(ValueError):
    pass


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


@dataclass
class GeneratedQuery:
    sql: str
    intent: str


class RuleBasedTextToSQL:
    """A transparent baseline. Replace this with a fine-tuned model adapter later."""

    def generate(self, question: str, dataset: DatasetInfo) -> GeneratedQuery:
        text = question.lower().strip()
        columns = [column.name for column in dataset.columns]
        numeric_columns = [
            column.name
            for column in dataset.columns
            if any(token in column.type.upper() for token in ("INT", "REAL", "FLOAT", "NUM", "DEC"))
        ]
        chosen_column = self._find_column(text, columns, numeric_columns)
        where = self._where_clauses(text, dataset, columns)
        where_sql = f" WHERE {' AND '.join(where)}" if where else ""
        table = quote(dataset.table_name)

        top_match = re.search(r"\btop\s+(\d+)\b", text)
        if top_match:
            metric = chosen_column or self._metric_after_by(text, columns, numeric_columns)
            if not metric:
                raise QueryUnderstandingError("Tell me which numeric column to rank by, for example: 'top 5 by sales'.")
            order = "ASC" if any(word in text for word in ("lowest", "smallest", "bottom")) else "DESC"
            return GeneratedQuery(
                f"SELECT * FROM {table}{where_sql} ORDER BY {quote(metric)} {order} LIMIT {int(top_match.group(1))}", "top_n"
            )

        if any(phrase in text for phrase in ("how many", "count ", "number of")):
            return GeneratedQuery(f"SELECT COUNT(*) AS count FROM {table}{where_sql}", "count")

        aggregate = self._aggregate(text)
        group_column = self._group_column(text, columns)
        if aggregate:
            metric = chosen_column or self._metric_after_by(text, columns, numeric_columns)
            if aggregate != "COUNT" and not metric:
                raise QueryUnderstandingError("I need a numeric column for that calculation, such as salary, sales, or marks.")
            expression = "COUNT(*)" if aggregate == "COUNT" else f"{aggregate}({quote(metric)})"
            alias = "count" if aggregate == "COUNT" else f"{aggregate.lower()}_{metric}"
            if group_column:
                return GeneratedQuery(
                    f"SELECT {quote(group_column)}, {expression} AS {quote(alias)} FROM {table}{where_sql} "
                    f"GROUP BY {quote(group_column)} ORDER BY {quote(alias)} DESC",
                    "grouped_aggregate",
                )
            return GeneratedQuery(f"SELECT {expression} AS {quote(alias)} FROM {table}{where_sql}", "aggregate")

        if any(word in text for word in ("highest", "largest", "maximum", "lowest", "smallest", "minimum")):
            metric = chosen_column or self._metric_after_by(text, columns, numeric_columns)
            if not metric:
                raise QueryUnderstandingError("Tell me which column defines highest or lowest.")
            direction = "ASC" if any(word in text for word in ("lowest", "smallest", "minimum")) else "DESC"
            return GeneratedQuery(f"SELECT * FROM {table}{where_sql} ORDER BY {quote(metric)} {direction} LIMIT 1", "extreme")

        if "sort" in text or "order" in text or "highest to lowest" in text or "lowest to highest" in text:
            metric = chosen_column or self._metric_after_by(text, columns, numeric_columns)
            if not metric:
                raise QueryUnderstandingError("Tell me which column to sort by.")
            direction = "ASC" if "lowest to highest" in text or "ascending" in text else "DESC"
            return GeneratedQuery(f"SELECT * FROM {table}{where_sql} ORDER BY {quote(metric)} {direction}", "sort")

        return GeneratedQuery(f"SELECT * FROM {table}{where_sql}", "filter")

    @staticmethod
    def _find_column(text: str, columns: list[str], numeric_columns: list[str]) -> str | None:
        mentions = [column for column in columns if re.search(rf"\b{re.escape(column.replace('_', ' '))}\b", text)]
        return next((column for column in mentions if column in numeric_columns), mentions[0] if mentions else None)

    @staticmethod
    def _metric_after_by(text: str, columns: list[str], numeric_columns: list[str]) -> str | None:
        match = re.search(r"\bby\s+([a-zA-Z_ ]+)", text)
        if match:
            fragment = match.group(1).strip()
            for column in numeric_columns + columns:
                if column.replace("_", " ") in fragment or column in fragment:
                    return column
        return None

    @staticmethod
    def _aggregate(text: str) -> str | None:
        if any(word in text for word in ("average", "avg", "mean")):
            return "AVG"
        if any(word in text for word in ("total", "sum")):
            return "SUM"
        if "maximum" in text or "max " in text:
            return "MAX"
        if "minimum" in text or "min " in text:
            return "MIN"
        return None

    @staticmethod
    def _group_column(text: str, columns: list[str]) -> str | None:
        match = re.search(r"\bby\s+([a-zA-Z_ ]+)", text)
        if match:
            for column in columns:
                if column.replace("_", " ") in match.group(1) or column in match.group(1):
                    return column
        return None

    @staticmethod
    def _where_clauses(text: str, dataset: DatasetInfo, columns: list[str]) -> list[str]:
        clauses: list[str] = []
        for column in columns:
            values = distinct_values(dataset.table_name, column)
            for value in values:
                if len(value) > 1 and re.search(rf"(?<!\w){re.escape(value.lower())}(?!\w)", text):
                    clauses.append(f"{quote(column)} = '{value.replace("'", "''")}'")
                    break
        for column in columns:
            human_name = column.replace("_", " ")
            match = re.search(rf"{re.escape(human_name)}\s*(?:is\s*)?(above|over|greater than|below|under|less than)\s*(\d+(?:\.\d+)?)", text)
            if match:
                op = ">" if match.group(1) in {"above", "over", "greater than"} else "<"
                clauses.append(f"{quote(column)} {op} {match.group(2)}")
        return clauses


generator = RuleBasedTextToSQL()
