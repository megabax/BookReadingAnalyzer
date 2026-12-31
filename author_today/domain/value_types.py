"""Типы метрик статистики author.today (URL valueType / fetch_runs.value_type)."""

from __future__ import annotations

from collections.abc import Iterable

from author_today.errors import ConfigError

DEFAULT_VALUE_TYPE = "hit"
VALUE_TYPES = frozenset({"hit", "time", "avgTime"})
VALUE_TYPE_ORDER = ("hit", "time", "avgTime")
VALUE_TYPE_LABELS = {
    "hit": "Просмотры (hit)",
    "time": "Время чтения (time)",
    "avgTime": "Среднее время (avgTime)",
}

# Короткие подписи колонок/осей в отчётах.
METRIC_COLUMN_LABELS = {
    "hit": "Просмотры",
    "time": "Время",
    "avgTime": "Среднее время",
}


def normalize_value_type(value: str) -> str:
    """Проверить и вернуть канонический value_type."""
    normalized = (value or "").strip()
    if normalized not in VALUE_TYPES:
        allowed = ", ".join(VALUE_TYPE_ORDER)
        raise ConfigError(
            f"Неизвестный value_type={value!r}. Допустимо: {allowed}"
        )
    return normalized


def normalize_value_types(values: Iterable[str]) -> tuple[str, ...]:
    """Уникальный упорядоченный список метрик (порядок VALUE_TYPE_ORDER)."""
    selected = {normalize_value_type(v) for v in values}
    if not selected:
        raise ConfigError("Укажите хотя бы одну метрику (hit / time / avgTime)")
    return tuple(v for v in VALUE_TYPE_ORDER if v in selected)


def metric_column_label(value_type: str) -> str:
    """Подпись значения метрики в таблицах/графиках."""
    metric = normalize_value_type(value_type)
    return METRIC_COLUMN_LABELS[metric]


def uses_sum_aggregation(value_type: str) -> bool:
    """hit/time суммируются; avgTime усредняется."""
    return normalize_value_type(value_type) != "avgTime"


def metric_report_caption(value_type: str) -> str:
    """Краткое пояснение агрегации для caption отчёта."""
    metric = normalize_value_type(value_type)
    label = metric_column_label(metric)
    if uses_sum_aggregation(metric):
        return f"Метрика: {VALUE_TYPE_LABELS[metric]} (SUM по дням/run)."
    return (
        f"Метрика: {VALUE_TYPE_LABELS[metric]} "
        f"(AVG по run за день, затем AVG по дням для «{label}» воронки)."
    )
