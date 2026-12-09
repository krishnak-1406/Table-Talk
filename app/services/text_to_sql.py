from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import DatasetInfo
from app.services.database import distinct_values


class QueryUnderstandingError(ValueError):
    pass


def quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _mask_spans(text: str, spans: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for idx in range(max(0, start), min(len(chars), end)):
            chars[idx] = " "
    return "".join(chars)


def _pluralize(word: str) -> list[str]:
    variants = [word]
    if word.endswith("y") and len(word) > 2 and word[-2] not in "aeiou":
        variants.append(f"{word[:-1]}ies")
    elif word.endswith(("s", "x", "z", "ch", "sh")):
        variants.append(f"{word}es")
    else:
        variants.append(f"{word}s")
    return variants


def _column_phrases(column: str) -> list[str]:
    base = column.replace("_", " ").lower().strip()
    words = base.split()
    if not words:
        return [base]
    phrases = {base, column.lower()}
    for plural_last in _pluralize(words[-1]):
        phrases.add(" ".join([*words[:-1], plural_last]))
    return sorted(phrases, key=len, reverse=True)


_COMPARISON_OPS: dict[str, str] = {
    "greater than": ">",
    "more than": ">",
    "higher than": ">",
    "above": ">",
    "over": ">",
    "at least": ">=",
    ">=": ">=",
    ">": ">",
    "less than": "<",
    "fewer than": "<",
    "lower than": "<",
    "below": "<",
    "under": "<",
    "at most": "<=",
    "<=": "<=",
    "<": "<",
    "equal to": "=",
    "equals": "=",
    "equal": "=",
    "=": "=",
}

_OP_PATTERN = (
    r"greater than|more than|higher than|above|over|at least|>=|>|"
    r"less than|fewer than|lower than|below|under|at most|<=|<|"
    r"equal to|equals|equal|="
)

_ORDINALS: dict[str, int] = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
    "sixth": 6,
    "6th": 6,
    "seventh": 7,
    "7th": 7,
    "eighth": 8,
    "8th": 8,
    "ninth": 9,
    "9th": 9,
    "tenth": 10,
    "10th": 10,
}

_SEMANTIC_COLUMNS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("oldest", "eldest", "youngest"), ("age",)),
    (("highest paid", "lowest paid", "richest", "poorest"), ("salary", "pay", "wage", "income")),
    (("most expensive", "cheapest", "costliest"), ("price", "cost", "amount", "sales", "revenue")),
    (("newest", "latest", "earliest", "most recent"), ("date", "joining_date", "created_at", "registered_at")),
]

_DESC_RANK_WORDS = ("oldest", "eldest", "highest", "largest", "biggest", "maximum", "max", "most", "richest", "costliest")
_ASC_RANK_WORDS = ("youngest", "lowest", "smallest", "minimum", "min", "fewest", "least", "bottom", "cheapest", "poorest", "earliest")
_RECORD_NOUNS = ("record", "records", "row", "rows", "people", "person", "employee", "employees", "entry", "entries", "item", "items")


@dataclass
class GeneratedQuery:
    sql: str
    intent: str


class RuleBasedTextToSQL:
    """A compositional rule-based Text-to-SQL engine for single-table analytics."""

    def generate(self, question: str, dataset: DatasetInfo) -> GeneratedQuery:
        raw_text = question.strip()
        text = raw_text.lower()
        columns = [column.name for column in dataset.columns]
        numeric_columns = [
            column.name
            for column in dataset.columns
            if any(token in column.type.upper() for token in ("INT", "REAL", "FLOAT", "NUM", "DEC"))
        ]
        table = quote(dataset.table_name)

        having_clauses, having_aggs, spans = self._extract_having(text, columns, numeric_columns)
        work_text = _mask_spans(text, spans)

        like_clauses, like_spans = self._extract_like_clauses(raw_text, work_text, columns)
        work_text = _mask_spans(work_text, like_spans)

        between_clauses, between_spans = self._extract_between_clauses(work_text, columns)
        work_text = _mask_spans(work_text, between_spans)

        numeric_clauses, numeric_spans = self._extract_numeric_clauses(work_text, columns)
        work_text = _mask_spans(work_text, numeric_spans)

        cat_clauses, multi_value_cols = self._extract_categorical_clauses(
            work_text, dataset, [c for c in columns if c not in numeric_columns]
        )

        where_clauses = [*like_clauses, *between_clauses, *numeric_clauses, *cat_clauses]
        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        having_sql = f" HAVING {' AND '.join(having_clauses)}" if having_clauses else ""

        # 1. Ordinal extreme (e.g. "second-highest age", "3rd lowest salary")
        ordinal_query = self._try_ordinal_extreme(work_text, table, where_clauses, columns, numeric_columns)
        if ordinal_query is not None:
            return ordinal_query

        # 2. Percentage / distribution queries (e.g. "country-wise gender distribution in percentage")
        pct_query = self._try_percentage_distribution(work_text, table, where_sql, columns, multi_value_cols)
        if pct_query is not None:
            return pct_query

        # 3. Grouped extreme ("which country has the highest number of records?")
        grouped_extreme = self._try_grouped_extreme(work_text, table, where_sql, columns, numeric_columns)
        if grouped_extreme is not None:
            return grouped_extreme

        # 4. Top-N / First-N / N youngest / N oldest
        top_n_query = self._try_top_or_limit(work_text, table, where_sql, columns, numeric_columns)
        if top_n_query is not None:
            return top_n_query

        # 5. Aggregations, counts, grouped aggregations, and HAVING queries
        agg_query = self._try_aggregation(
            work_text, table, where_sql, having_sql, having_aggs, columns, numeric_columns, multi_value_cols
        )
        if agg_query is not None:
            return agg_query

        # 6. Single extreme (e.g. "find the oldest person", "highest salary")
        extreme_query = self._try_single_extreme(work_text, table, where_sql, columns, numeric_columns)
        if extreme_query is not None:
            return extreme_query

        # 7. Sort / Order By
        sort_query = self._try_sort(work_text, table, where_sql, columns, numeric_columns)
        if sort_query is not None:
            return sort_query

        # 8. Projection or filtered table scan
        selected = self._extract_projection_columns(work_text, columns)
        select_sql = ", ".join(quote(col) for col in selected) if selected else "*"
        return GeneratedQuery(f"SELECT {select_sql} FROM {table}{where_sql}", "filter")

    # ------------------------------------------------------------------
    # Column & semantic lookup helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_mentioned_columns(text: str, columns: list[str], allow_partial: bool = False) -> list[str]:
        candidates: list[tuple[int, str]] = []
        masked = text
        # Match longer multi-word column names first so `first name` wins over `name`.
        ordered = sorted(columns, key=lambda c: len(c), reverse=True)
        for col in ordered:
            for phrase in _column_phrases(col):
                match = re.search(rf"\b{re.escape(phrase)}\b", masked)
                if match:
                    candidates.append((match.start(), col))
                    masked = _mask_spans(masked, [(match.start(), match.end())])
                    break
        if candidates or not allow_partial:
            candidates.sort(key=lambda item: item[0])
            return list(dict.fromkeys(col for _, col in candidates))

        # Partial fallback for queries like "on each date" when column is `joining_date`.
        for col in ordered:
            tokens = col.lower().split("_")
            for token in tokens:
                if len(token) >= 3:
                    match = re.search(rf"\b{re.escape(token)}s?\b", masked)
                    if match:
                        candidates.append((match.start(), col))
                        break
        candidates.sort(key=lambda item: item[0])
        return list(dict.fromkeys(col for _, col in candidates))

    @classmethod
    def _pick_metric_column(
        cls, text: str, columns: list[str], numeric_columns: list[str], allow_non_numeric: bool = False
    ) -> str | None:
        mentioned = cls._find_mentioned_columns(text, columns, allow_partial=True)
        for col in mentioned:
            if col in numeric_columns:
                return col
        for keywords, target_names in _SEMANTIC_COLUMNS:
            if any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in keywords):
                for target in target_names:
                    for col in columns:
                        if col.lower() == target:
                            return col
                for target in target_names:
                    for col in columns:
                        if target in col.lower():
                            return col
        match = re.search(r"\bby\s+([a-zA-Z0-9_ ]+)", text)
        if match:
            fragment_cols = cls._find_mentioned_columns(match.group(1), columns, allow_partial=True)
            for col in fragment_cols:
                if col in numeric_columns or allow_non_numeric:
                    return col
        if allow_non_numeric and mentioned:
            return mentioned[0]
        return None

    # ------------------------------------------------------------------
    # Clause extractors
    # ------------------------------------------------------------------

    @classmethod
    def _extract_having(
        cls, text: str, columns: list[str], numeric_columns: list[str]
    ) -> tuple[list[str], list[tuple[str, str | None]], list[tuple[int, int]]]:
        clauses: list[str] = []
        aggs: list[tuple[str, str | None]] = []
        spans: list[tuple[int, int]] = []

        pattern = re.compile(
            rf"\b(?:where|with|having)\s+(?:the\s+)?"
            rf"(average|avg|mean|total|sum|maximum|max|minimum|min|count|number of)\s+"
            rf"(?:of\s+)?([a-zA-Z0-9_ ]+?)\s+(?:is\s+)?({_OP_PATTERN})\s*(\d+(?:\.\d+)?)"
        )
        for match in pattern.finditer(text):
            agg_word, target_phrase, op_word, value = match.groups()
            agg_func = cls._normalize_agg_word(agg_word)
            op = _COMPARISON_OPS[op_word]
            if agg_func == "COUNT":
                clauses.append(f"COUNT(*) {op} {value}")
                aggs.append(("COUNT", None))
            else:
                metric = cls._pick_metric_column(target_phrase, columns, numeric_columns)
                if not metric:
                    continue
                clauses.append(f"{agg_func}({quote(metric)}) {op} {value}")
                aggs.append((agg_func, metric))
            spans.append((match.start(), match.end()))
        return clauses, aggs, spans

    @classmethod
    def _build_phrase_map(cls, columns: list[str]) -> tuple[dict[str, str], str]:
        phrase_to_col: dict[str, str] = {}
        for col in sorted(columns, key=len, reverse=True):
            for phrase in _column_phrases(col):
                phrase_to_col.setdefault(phrase, col)
        # Add unambiguous single-word token aliases (e.g. "date" -> "joining_date")
        token_counts: dict[str, list[str]] = {}
        for col in columns:
            for token in col.lower().split("_"):
                if len(token) >= 3:
                    for variant in _pluralize(token):
                        token_counts.setdefault(variant, []).append(col)
        for token, cols in token_counts.items():
            if len(cols) == 1:
                phrase_to_col.setdefault(token, cols[0])

        ordered_phrases = sorted(phrase_to_col.keys(), key=len, reverse=True)
        pattern = "|".join(re.escape(p) for p in ordered_phrases)
        return phrase_to_col, pattern

    @classmethod
    def _extract_like_clauses(
        cls, raw_text: str, work_text: str, columns: list[str]
    ) -> tuple[list[str], list[tuple[int, int]]]:
        clauses: list[str] = []
        spans: list[tuple[int, int]] = []
        phrase_to_col, col_pattern = cls._build_phrase_map(columns)
        if not col_pattern:
            return clauses, spans

        pattern = re.compile(
            rf"\b({col_pattern})\b\s+(?:that\s+|which\s+)?(starts\s+with|starting\s+with|begins\s+with|beginning\s+with|"
            r"ends\s+with|ending\s+with|contains|containing|includes|including)\s+"
            r"(?:'([^']+)'|\"([^\"]+)\"|([a-zA-Z0-9_.-]+))"
        )
        for match in pattern.finditer(work_text):
            col_phrase, op_word, q1, q2, unquoted = match.groups()
            col = phrase_to_col[col_phrase]
            start, end = match.span()
            if q1 is not None or q2 is not None:
                raw_sub = raw_text[match.start(3) if q1 is not None else match.start(4) : match.end(3) if q1 is not None else match.end(4)]
                literal = raw_sub or (q1 if q1 is not None else q2)
            else:
                literal = unquoted
            escaped = literal.lower().replace("'", "''")
            if op_word.startswith(("starts", "starting", "begins", "beginning")):
                like_expr = f"'{escaped}%'"
            elif op_word.startswith(("ends", "ending")):
                like_expr = f"'%{escaped}'"
            else:
                like_expr = f"'%{escaped}%'"
            clauses.append(f"LOWER({quote(col)}) LIKE {like_expr}")
            spans.append((start, end))
        return clauses, spans

    @classmethod
    def _extract_between_clauses(cls, work_text: str, columns: list[str]) -> tuple[list[str], list[tuple[int, int]]]:
        clauses: list[str] = []
        spans: list[tuple[int, int]] = []
        phrase_to_col, col_pattern = cls._build_phrase_map(columns)
        if not col_pattern:
            return clauses, spans

        pattern = re.compile(
            rf"\b({col_pattern})\b\s+(?:is\s+|are\s+)?(?:between|from)\s+(\d+(?:\.\d+)?)\s+(?:and|to)\s+(\d+(?:\.\d+)?)"
        )
        for match in pattern.finditer(work_text):
            col_phrase, low, high = match.groups()
            col = phrase_to_col[col_phrase]
            if float(low) > float(high):
                low, high = high, low
            clauses.append(f"{quote(col)} BETWEEN {low} AND {high}")
            spans.append((match.start(), match.end()))
        return clauses, spans

    @classmethod
    def _extract_numeric_clauses(cls, work_text: str, columns: list[str]) -> tuple[list[str], list[tuple[int, int]]]:
        clauses: list[str] = []
        spans: list[tuple[int, int]] = []
        phrase_to_col, col_pattern = cls._build_phrase_map(columns)

        if col_pattern:
            pattern = re.compile(rf"\b({col_pattern})\b\s+(?:is\s+|are\s+)?({_OP_PATTERN})\s*(\d+(?:\.\d+)?)")
            for match in pattern.finditer(work_text):
                col_phrase, op_word, value = match.groups()
                col = phrase_to_col[col_phrase]
                op = _COMPARISON_OPS[op_word]
                clauses.append(f"{quote(col)} {op} {value}")
                spans.append((match.start(), match.end()))

        age_col = next((c for c in columns if c.lower() == "age"), None)
        if age_col:
            for match in re.finditer(r"\b(older|younger)\s+than\s+(\d+(?:\.\d+)?)\b", work_text):
                op = ">" if match.group(1) == "older" else "<"
                clauses.append(f"{quote(age_col)} {op} {match.group(2)}")
                spans.append((match.start(), match.end()))

        return clauses, spans

    @staticmethod
    def _extract_categorical_clauses(
        work_text: str, dataset: DatasetInfo, text_columns: list[str]
    ) -> tuple[list[str], list[str]]:
        clauses: list[str] = []
        multi_value_cols: list[str] = []
        for column in text_columns:
            values = distinct_values(dataset.table_name, column)
            matched_values: list[str] = []
            # Match longer values first so "United States" beats "States".
            for value in sorted(values, key=len, reverse=True):
                if len(value) > 1 and re.search(rf"(?<!\w){re.escape(value.lower())}(?!\w)", work_text):
                    if value not in matched_values:
                        matched_values.append(value)
            if len(matched_values) == 1:
                clauses.append(f"{quote(column)} = {_sql_literal(matched_values[0])}")
            elif len(matched_values) > 1:
                literals = ", ".join(_sql_literal(val) for val in matched_values)
                clauses.append(f"{quote(column)} IN ({literals})")
                multi_value_cols.append(column)
        return clauses, multi_value_cols

    # ------------------------------------------------------------------
    # Query shape builders
    # ------------------------------------------------------------------

    @classmethod
    def _try_ordinal_extreme(
        cls,
        text: str,
        table: str,
        where_clauses: list[str],
        columns: list[str],
        numeric_columns: list[str],
    ) -> GeneratedQuery | None:
        ord_keys = "|".join(re.escape(k) for k in _ORDINALS)
        rank_words = "|".join(_DESC_RANK_WORDS + _ASC_RANK_WORDS)
        match = re.search(rf"\b({ord_keys}|\d+(?:st|nd|rd|th))\s*[-\s]+\s*({rank_words})\b", text)
        if not match:
            return None

        ord_token, rank_word = match.group(1), match.group(2)
        if ord_token in _ORDINALS:
            k = _ORDINALS[ord_token]
        else:
            k = int(re.match(r"(\d+)", ord_token).group(1))
        if k < 1:
            return None
        offset = k - 1

        metric = cls._pick_metric_column(text, columns, numeric_columns)
        if not metric:
            raise QueryUnderstandingError("Tell me which numeric column to rank by, for example: 'second-highest age'.")
        direction = "ASC" if rank_word in _ASC_RANK_WORDS else "DESC"

        sub_where = [*where_clauses, f"{quote(metric)} IS NOT NULL"]
        sub_where_sql = f" WHERE {' AND '.join(sub_where)}"
        subquery = f"SELECT DISTINCT {quote(metric)} FROM {table}{sub_where_sql} ORDER BY {quote(metric)} {direction} LIMIT 1 OFFSET {offset}"

        if any(re.search(rf"\b{noun}\b", text) for noun in ("person", "people", "employee", "employees", "who has")):
            where_prefix = f"{' AND '.join(where_clauses)} AND " if where_clauses else ""
            return GeneratedQuery(f"SELECT * FROM {table} WHERE {where_prefix}{quote(metric)} = ({subquery})", "extreme")

        alias = f"{ord_token}_{rank_word}_{metric}".replace(" ", "_").lower()
        return GeneratedQuery(
            f"SELECT DISTINCT {quote(metric)} AS {quote(alias)} FROM {table}{sub_where_sql} ORDER BY {quote(metric)} {direction} LIMIT 1 OFFSET {offset}",
            "aggregate",
        )

    @classmethod
    def _try_percentage_distribution(
        cls,
        text: str,
        table: str,
        where_sql: str,
        columns: list[str],
        multi_value_cols: list[str],
    ) -> GeneratedQuery | None:
        if not any(word in text for word in ("percentage", "percent", "%", "distribution", "proportion", "share")):
            return None

        group_cols, partition_cols = cls._extract_group_and_partition_columns(text, columns, multi_value_cols)
        if not group_cols:
            # Fallback to any mentioned columns in the question
            group_cols = cls._find_mentioned_columns(text, columns, allow_partial=True)
        if not group_cols:
            raise QueryUnderstandingError("Tell me which column to compute the percentage distribution for.")

        group_select = ", ".join(quote(col) for col in group_cols)
        partition_sql = f"PARTITION BY {', '.join(quote(col) for col in partition_cols)}" if partition_cols else ""
        order_parts = [f"{quote(col)} ASC" for col in partition_cols] + [f"{quote('percentage')} DESC"]
        order_sql = ", ".join(order_parts)

        sql = (
            f"SELECT {group_select}, COUNT(*) AS {quote('count')}, "
            f"ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER ({partition_sql}), 2) AS {quote('percentage')} "
            f"FROM {table}{where_sql} GROUP BY {group_select} ORDER BY {order_sql}"
        )
        return GeneratedQuery(sql, "percentage")

    @classmethod
    def _try_grouped_extreme(
        cls,
        text: str,
        table: str,
        where_sql: str,
        columns: list[str],
        numeric_columns: list[str],
    ) -> GeneratedQuery | None:
        match = re.search(
            r"\bwhich\s+([a-zA-Z0-9_ ]+?)\s+(?:has|have)\s+(?:the\s+)?"
            r"(highest|most|largest|greatest|maximum|lowest|fewest|least|smallest|minimum)\s+(.*)",
            text,
        )
        if not match:
            return None

        group_fragment, extreme_word, rest = match.groups()
        group_cols = cls._find_mentioned_columns(group_fragment, columns, allow_partial=True)
        if not group_cols:
            return None
        group_col = group_cols[0]
        direction = "ASC" if extreme_word in _ASC_RANK_WORDS else "DESC"

        aggs = cls._detect_aggregates(rest, columns, numeric_columns)
        if aggs and aggs[0][0] != "COUNT":
            agg_func, metric = aggs[0]
            expr = f"ROUND(AVG({quote(metric)}), 2)" if agg_func == "AVG" else f"{agg_func}({quote(metric)})"
            alias = f"{agg_func.lower()}_{metric}"
        else:
            expr = "COUNT(*)"
            alias = "count"

        sql = (
            f"SELECT {quote(group_col)}, {expr} AS {quote(alias)} FROM {table}{where_sql} "
            f"GROUP BY {quote(group_col)} ORDER BY {quote(alias)} {direction} LIMIT 1"
        )
        return GeneratedQuery(sql, "grouped_extreme")

    @classmethod
    def _try_top_or_limit(
        cls,
        text: str,
        table: str,
        where_sql: str,
        columns: list[str],
        numeric_columns: list[str],
    ) -> GeneratedQuery | None:
        selected = cls._extract_projection_columns(text, columns)
        select_sql = ", ".join(quote(col) for col in selected) if selected else "*"

        ranked_match = re.search(r"\b(top|bottom)\s+(\d+)\b", text)
        num_rank_match = re.search(
            rf"\b(\d+)\s+({'|'.join(_DESC_RANK_WORDS + _ASC_RANK_WORDS)})\b",
            text,
        )
        first_last_match = re.search(r"\b(first|last|limit)\s+(\d+)\b", text)

        if ranked_match or num_rank_match:
            if ranked_match:
                keyword, limit_n = ranked_match.group(1), int(ranked_match.group(2))
            else:
                limit_n, keyword = int(num_rank_match.group(1)), num_rank_match.group(2)

            metric = cls._pick_metric_column(text, columns, numeric_columns)
            if not metric:
                if ranked_match and ranked_match.group(1) == "top" and not any(
                    word in text for word in _DESC_RANK_WORDS + _ASC_RANK_WORDS if word != "top"
                ) and " by " not in text:
                    return GeneratedQuery(f"SELECT {select_sql} FROM {table}{where_sql} LIMIT {limit_n}", "top_n")
                raise QueryUnderstandingError("Tell me which numeric column to rank by, for example: 'top 5 by sales'.")

            is_asc = keyword in _ASC_RANK_WORDS or any(
                re.search(rf"\b{w}\b", text) for w in _ASC_RANK_WORDS
            )
            order = "ASC" if is_asc else "DESC"
            return GeneratedQuery(
                f"SELECT {select_sql} FROM {table}{where_sql} ORDER BY {quote(metric)} {order} LIMIT {limit_n}",
                "top_n",
            )

        if first_last_match:
            kind, limit_n = first_last_match.group(1), int(first_last_match.group(2))
            metric = cls._pick_metric_column(text, columns, numeric_columns)
            if metric and any(w in text for w in ("sorted", "order", *_DESC_RANK_WORDS, *_ASC_RANK_WORDS)):
                order = "ASC" if kind == "first" or any(w in text for w in _ASC_RANK_WORDS) else "DESC"
                return GeneratedQuery(
                    f"SELECT {select_sql} FROM {table}{where_sql} ORDER BY {quote(metric)} {order} LIMIT {limit_n}",
                    "top_n",
                )
            return GeneratedQuery(f"SELECT {select_sql} FROM {table}{where_sql} LIMIT {limit_n}", "top_n")

        return None

    @classmethod
    def _try_aggregation(
        cls,
        text: str,
        table: str,
        where_sql: str,
        having_sql: str,
        having_aggs: list[tuple[str, str | None]],
        columns: list[str],
        numeric_columns: list[str],
        multi_value_cols: list[str],
    ) -> GeneratedQuery | None:
        aggs = cls._detect_aggregates(text, columns, numeric_columns)
        group_cols, _ = cls._extract_group_and_partition_columns(text, columns, multi_value_cols)

        if having_sql and not group_cols:
            before_where = re.split(r"\b(?:where|with|having)\b", text, maxsplit=1)[0]
            group_cols = cls._find_mentioned_columns(before_where, columns, allow_partial=True)

        if not aggs and having_aggs:
            aggs = list(having_aggs)

        if not aggs and not group_cols and not having_sql:
            return None

        if not aggs:
            aggs = [("COUNT", None)]

        agg_expressions: list[str] = []
        aliases: list[str] = []
        for agg_func, metric in aggs:
            if agg_func == "COUNT":
                agg_expressions.append(f"COUNT(*) AS {quote('count')}")
                aliases.append("count")
            else:
                if not metric:
                    raise QueryUnderstandingError("I need a numeric column for that calculation, such as age, salary, or sales.")
                alias = f"{agg_func.lower()}_{metric}"
                expr = f"ROUND(AVG({quote(metric)}), 2)" if agg_func == "AVG" else f"{agg_func}({quote(metric)})"
                agg_expressions.append(f"{expr} AS {quote(alias)}")
                aliases.append(alias)

        agg_select = ", ".join(agg_expressions)
        if group_cols:
            group_select = ", ".join(quote(col) for col in group_cols)
            order_sql = cls._group_order_by(group_cols, aliases[0], columns)
            sql = (
                f"SELECT {group_select}, {agg_select} FROM {table}{where_sql} "
                f"GROUP BY {group_select}{having_sql} ORDER BY {order_sql}"
            )
            return GeneratedQuery(sql, "grouped_aggregate")

        intent = "count" if len(aggs) == 1 and aggs[0][0] == "COUNT" else "aggregate"
        return GeneratedQuery(f"SELECT {agg_select} FROM {table}{where_sql}", intent)

    @classmethod
    def _try_single_extreme(
        cls,
        text: str,
        table: str,
        where_sql: str,
        columns: list[str],
        numeric_columns: list[str],
    ) -> GeneratedQuery | None:
        extreme_words = ("highest", "largest", "biggest", "maximum", "oldest", "eldest", "lowest", "smallest", "minimum", "youngest")
        if not any(re.search(rf"\b{w}\b", text) for w in extreme_words):
            return None
        metric = cls._pick_metric_column(text, columns, numeric_columns)
        if not metric:
            raise QueryUnderstandingError("Tell me which column defines highest or lowest.")
        direction = "ASC" if any(re.search(rf"\b{w}\b", text) for w in _ASC_RANK_WORDS) else "DESC"
        return GeneratedQuery(f"SELECT * FROM {table}{where_sql} ORDER BY {quote(metric)} {direction} LIMIT 1", "extreme")

    @classmethod
    def _try_sort(
        cls,
        text: str,
        table: str,
        where_sql: str,
        columns: list[str],
        numeric_columns: list[str],
    ) -> GeneratedQuery | None:
        if not any(
            token in text
            for token in ("sort", "sorted", "order by", "ordered by", "highest to lowest", "lowest to highest", "ascending", "descending")
        ) and not re.search(r"\b(?:asc|desc)\b", text):
            return None

        metric = cls._pick_metric_column(text, columns, numeric_columns, allow_non_numeric=True)
        if not metric:
            raise QueryUnderstandingError("Tell me which column to sort by.")
        direction = (
            "ASC"
            if (
                any(phrase in text for phrase in ("ascending", "lowest to highest", "smallest to largest", "youngest to oldest", "earliest to latest", "a to z"))
                or re.search(r"\basc\b", text)
            )
            else "DESC"
        )
        selected = cls._extract_projection_columns(text, columns)
        select_sql = ", ".join(quote(col) for col in selected) if selected else "*"
        return GeneratedQuery(f"SELECT {select_sql} FROM {table}{where_sql} ORDER BY {quote(metric)} {direction}", "sort")

    # ------------------------------------------------------------------
    # Shared aggregate, group, and projection helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_agg_word(word: str) -> str:
        word = word.lower().strip()
        if word in ("average", "avg", "mean"):
            return "AVG"
        if word in ("total", "sum"):
            return "SUM"
        if word in ("maximum", "max", "highest", "largest"):
            return "MAX"
        if word in ("minimum", "min", "lowest", "smallest"):
            return "MIN"
        return "COUNT"

    @classmethod
    def _detect_aggregates(cls, text: str, columns: list[str], numeric_columns: list[str]) -> list[tuple[str, str | None]]:
        found: list[tuple[int, str]] = []
        agg_patterns = [
            ("AVG", r"\b(?:average|avg|mean)\b"),
            ("SUM", r"\bsum\b|\btotal(?!\s+number\s+of)\b"),
            ("MAX", r"\b(?:maximum|max)\b"),
            ("MIN", r"\b(?:minimum|min)\b"),
            ("COUNT", r"\b(?:how many|count|number of)\b"),
        ]
        # Only treat "highest/lowest" as MAX/MIN aggregate when paired with another aggregate (e.g. "highest and lowest age").
        if re.search(r"\b(?:highest|largest)\b.*\b(?:lowest|smallest)\b|\b(?:lowest|smallest)\b.*\b(?:highest|largest)\b", text):
            agg_patterns.append(("MAX", r"\b(?:highest|largest)\b"))
            agg_patterns.append(("MIN", r"\b(?:lowest|smallest)\b"))

        for func, pat in agg_patterns:
            match = re.search(pat, text)
            if match:
                found.append((match.start(), func))

        found.sort(key=lambda item: item[0])
        deduped_funcs = list(dict.fromkeys(func for _, func in found))
        if not deduped_funcs:
            return []

        # If COUNT appears alongside AVG/SUM/MAX/MIN only as noise, keep distinct funcs;
        # typically a query has either COUNT or numeric aggregates.
        metric = cls._pick_metric_column(text, columns, numeric_columns)
        result: list[tuple[str, str | None]] = []
        for func in deduped_funcs:
            if func == "COUNT":
                result.append(("COUNT", None))
            else:
                result.append((func, metric))
        return result

    @classmethod
    def _extract_group_and_partition_columns(
        cls, text: str, columns: list[str], multi_value_cols: list[str]
    ) -> tuple[list[str], list[str]]:
        ordered: list[tuple[int, str]] = []
        partition_cols: list[str] = []

        # 1. "<col>-wise" or "<col> wise" -> strong outer partition signal
        for match in re.finditer(r"\b([a-zA-Z0-9_]+)\s*[-\s]wise\b", text):
            cols = cls._find_mentioned_columns(match.group(1), columns, allow_partial=True)
            for col in cols:
                ordered.append((match.start(), col))
                if col not in partition_cols:
                    partition_cols.append(col)

        # 2. "in each <col>", "for each <col>", "on each <col>", "each <col>", "per <col>"
        for match in re.finditer(r"\b(?:(?:in|for|on|by|of)\s+)?(?:each|every|per)\s+([a-zA-Z0-9_ ]+?)(?=\s+(?:in|for|on|by|per|with|where|having|and|or|is)\b|[?.!,]|$)", text):
            cols = cls._find_mentioned_columns(match.group(1), columns, allow_partial=True)
            for col in cols:
                ordered.append((match.start(), col))
                # "in each country" at the end of "... gender in each country" acts as outer partition.
                if match.group(0).startswith("in each") and col not in partition_cols:
                    partition_cols.append(col)

        # 3. "grouped by <col>" or "by <col>" (excluding "sort by" / "order by")
        if not re.search(r"\b(?:sort|sorted|order|ordered)\s+by\b", text):
            for match in re.finditer(r"\b(?:grouped\s+)?by\s+([a-zA-Z0-9_ ,and]+?)(?=\s+(?:where|with|having|in\s+percentage|in\s+asc|in\s+desc)\b|[?.!]|$)", text):
                cols = cls._find_mentioned_columns(match.group(1), columns, allow_partial=True)
                for col in cols:
                    ordered.append((match.start(), col))

        # 4. Distribution queries like "country-wise gender distribution" where "gender" precedes "distribution"
        dist_match = re.search(r"\b([a-zA-Z0-9_ ]+?)\s+(?:distribution|breakdown|split|share|proportion)\b", text)
        if dist_match:
            cols = cls._find_mentioned_columns(dist_match.group(1), columns, allow_partial=True)
            for col in cols:
                ordered.append((dist_match.start(), col))

        ordered.sort(key=lambda item: item[0])
        group_cols = list(dict.fromkeys(col for _, col in ordered))

        # 5. Multiple categorical values of the same column (e.g. "male and female")
        for col in multi_value_cols:
            if col not in group_cols:
                group_cols.append(col)

        return group_cols, partition_cols

    @staticmethod
    def _group_order_by(group_cols: list[str], primary_alias: str, all_columns: list[str]) -> str:
        if len(group_cols) == 1 and "date" in group_cols[0].lower():
            return f"{quote(group_cols[0])} ASC"
        if len(group_cols) >= 2:
            # Group outer context cleanly, then sort by metric descending.
            return f"{quote(group_cols[-1])} ASC, {quote(primary_alias)} DESC"
        return f"{quote(primary_alias)} DESC"

    @classmethod
    def _extract_projection_columns(cls, text: str, columns: list[str]) -> list[str]:
        match = re.search(
            r"\b(?:display|show|list|select|get|give me|print|return)\s+(?:only\s+)?(?:the\s+)?(.+?)"
            r"(?=\s+(?:of\s+all|of\s+people|of\s+employees|from\s+the|where|whose|with|sorted|ordered)\b|[?.!]|$)",
            text,
        )
        if not match:
            return []
        fragment = match.group(1)
        if any(re.search(rf"\b{noun}\b", fragment) for noun in _RECORD_NOUNS):
            return []
        if re.search(r"\ball\s+(?:data|columns|fields)\b", fragment):
            return []
        cols = cls._find_mentioned_columns(fragment, columns, allow_partial=False)
        return cols


generator = RuleBasedTextToSQL()
