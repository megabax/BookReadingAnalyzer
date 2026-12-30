"""Покрытие дней chapter_reads и пропуски для UI / CLI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from author_today.domain.value_types import DEFAULT_VALUE_TYPE, normalize_value_type
from author_today.errors import ConfigError
from author_today.storage.factory import get_repository
from author_today.storage.load_gaps import (
    DateRange,
    DayCoverageStatus,
    RunGapReport,
    build_run_gap_reports,
    classify_day,
    contiguous_ranges,
    iter_period_days,
)
from author_today.storage.mssql_repo import RunDateCoverage
from config.settings import Settings


@dataclass(frozen=True)
class CalendarDay:
    day: date
    status: DayCoverageStatus


@dataclass(frozen=True)
class BookCoverageReport:
    book_id: int
    value_type: str
    period_start: date
    period_end: date
    days: tuple[CalendarDay, ...]
    run_reports: tuple[RunGapReport, ...]
    open_gap_ranges: tuple[DateRange, ...]
    claimed_gap_ranges: tuple[DateRange, ...]

    @property
    def covered_count(self) -> int:
        return sum(1 for d in self.days if d.status == "covered")

    @property
    def open_gap_count(self) -> int:
        return sum(1 for d in self.days if d.status == "gap_open")

    @property
    def claimed_gap_count(self) -> int:
        return sum(1 for d in self.days if d.status == "gap_claimed")


def _filter_coverage(
    coverage: list[RunDateCoverage],
    *,
    value_type: str,
) -> list[RunDateCoverage]:
    metric = normalize_value_type(value_type)
    return [run for run in coverage if normalize_value_type(run.value_type) == metric]


def load_run_gap_reports(
    settings: Settings,
    *,
    book_id: int | None = None,
    value_type: str | None = None,
) -> list[RunGapReport]:
    """Отчёты по пропускам внутри заявленных периодов fetch_runs."""
    if not settings.has_mssql():
        raise ConfigError("MS SQL не настроен. Задайте MSSQL_* в .env.")
    repo = get_repository(settings)
    coverage = repo.list_run_date_coverage(book_id=book_id)
    if value_type is not None:
        coverage = _filter_coverage(coverage, value_type=value_type)
    return build_run_gap_reports(coverage)


def load_book_coverage(
    settings: Settings,
    book_id: int,
    period_start: date,
    period_end: date,
    *,
    value_type: str = DEFAULT_VALUE_TYPE,
) -> BookCoverageReport:
    """Календарь покрытия книги за период + run-отчёты по выбранной метрике."""
    if period_start > period_end:
        raise ValueError("Начало периода должно быть не позже конца.")
    if not settings.has_mssql():
        raise ConfigError("MS SQL не настроен. Задайте MSSQL_* в .env.")

    metric = normalize_value_type(value_type)
    repo = get_repository(settings)
    coverage = _filter_coverage(
        repo.list_run_date_coverage(book_id=book_id),
        value_type=metric,
    )
    run_reports = tuple(build_run_gap_reports(coverage))

    covered_days: set[date] = set()
    claimed_days: set[date] = set()
    for run in coverage:
        for day in run.read_dates:
            if period_start <= day <= period_end:
                covered_days.add(day)
        for day in iter_period_days(run.period_start, run.period_end):
            if period_start <= day <= period_end:
                claimed_days.add(day)

    days: list[CalendarDay] = []
    open_days: list[date] = []
    claimed_gap_days: list[date] = []
    for day in iter_period_days(period_start, period_end):
        status = classify_day(
            day, covered_days=covered_days, claimed_days=claimed_days
        )
        days.append(CalendarDay(day=day, status=status))
        if status == "gap_open":
            open_days.append(day)
        elif status == "gap_claimed":
            claimed_gap_days.append(day)

    return BookCoverageReport(
        book_id=book_id,
        value_type=metric,
        period_start=period_start,
        period_end=period_end,
        days=tuple(days),
        run_reports=run_reports,
        open_gap_ranges=tuple(contiguous_ranges(open_days)),
        claimed_gap_ranges=tuple(contiguous_ranges(claimed_gap_days)),
    )
