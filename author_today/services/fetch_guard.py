"""Проверка пересечения периода с уже загруженными fetch_runs / sale_runs."""

from __future__ import annotations

from datetime import date
from typing import Iterable

from author_today.domain.value_types import normalize_value_types
from author_today.errors import ConfigError, DuplicateFetchError
from author_today.storage.mssql_repo import (
    LoadedSaleRun,
    MssqlReadRepository,
    OverlappingRun,
)
from config.settings import Settings


def _format_read_conflicts(
    book_id: int,
    period_start: date,
    period_end: date,
    overlaps: list[OverlappingRun],
) -> str:
    parts = [
        (
            f"{o.value_type} (run_id={o.run_id}, "
            f"{o.period_start.isoformat()} — {o.period_end.isoformat()})"
        )
        for o in overlaps
    ]
    conflicts = "; ".join(parts)
    return (
        f"Загрузка отменена: период {period_start.isoformat()} — "
        f"{period_end.isoformat()} для книги {book_id} пересекается с уже "
        f"загруженным: {conflicts}. Удалите run на вкладке «Загрузка» или "
        f"выберите другой период/метрику."
    )


def _format_sale_conflicts(
    book_id: int,
    period_start: date,
    period_end: date,
    overlaps: list[LoadedSaleRun],
) -> str:
    parts = [
        (
            f"run_id={o.run_id}, "
            f"{o.period_start.isoformat()} — {o.period_end.isoformat()}"
        )
        for o in overlaps
    ]
    conflicts = "; ".join(parts)
    return (
        f"Загрузка продаж отменена: период {period_start.isoformat()} — "
        f"{period_end.isoformat()} для книги {book_id} пересекается с уже "
        f"загруженным: {conflicts}. Удалите sale_run на вкладке «Загрузка» "
        f"или выберите другой период."
    )


def assert_no_overlapping_reads(
    settings: Settings,
    book_id: int,
    period_start: date,
    period_end: date,
    value_types: Iterable[str],
) -> None:
    """
    Бросить DuplicateFetchError, если есть пересечение периода × value_type.

    Вызывать только когда планируется сохранение в MS SQL.
    """
    if period_start > period_end:
        raise ValueError("Начало периода должно быть не позже конца.")
    if not settings.has_mssql():
        raise ConfigError(
            "MS SQL не настроен. Задайте MSSQL_* в .env для проверки дублей."
        )
    metrics = normalize_value_types(value_types)
    repo = MssqlReadRepository(settings)
    overlaps = repo.list_overlapping_runs(
        book_id, period_start, period_end, metrics
    )
    if overlaps:
        raise DuplicateFetchError(
            _format_read_conflicts(book_id, period_start, period_end, overlaps)
        )


def assert_no_overlapping_sales(
    settings: Settings,
    book_id: int,
    period_start: date,
    period_end: date,
) -> None:
    """Бросить DuplicateFetchError при пересечении с существующими sale_runs."""
    if period_start > period_end:
        raise ValueError("Начало периода должно быть не позже конца.")
    if not settings.has_mssql():
        raise ConfigError(
            "MS SQL не настроен. Задайте MSSQL_* в .env для проверки дублей."
        )
    repo = MssqlReadRepository(settings)
    overlaps = repo.list_overlapping_sale_runs(book_id, period_start, period_end)
    if overlaps:
        raise DuplicateFetchError(
            _format_sale_conflicts(book_id, period_start, period_end, overlaps)
        )
