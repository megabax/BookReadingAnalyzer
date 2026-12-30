"""Проверка пропусков дней в загрузках (fetch_runs vs chapter_reads)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable, Literal

DayCoverageStatus = Literal["covered", "gap_claimed", "gap_open"]


@dataclass(frozen=True)
class RunGapReport:
    run_id: int
    book_id: int
    book_title: str | None
    period_start: date
    period_end: date
    fetched_at: date | str
    expected_days: int
    actual_days: int
    missing_days: tuple[date, ...]
    value_type: str = "hit"

    @property
    def has_gaps(self) -> bool:
        return bool(self.missing_days)


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date

    @property
    def day_count(self) -> int:
        return (self.end - self.start).days + 1


def iter_period_days(period_start: date, period_end: date):
    current = period_start
    while current <= period_end:
        yield current
        current += timedelta(days=1)


def expected_day_count(period_start: date, period_end: date) -> int:
    if period_start > period_end:
        return 0
    return (period_end - period_start).days + 1


def find_missing_days(
    period_start: date,
    period_end: date,
    actual_dates: set[date] | frozenset[date],
) -> list[date]:
    """Дни из [period_start, period_end], которых нет в actual_dates."""
    if period_start > period_end:
        return []
    missing: list[date] = []
    for day in iter_period_days(period_start, period_end):
        if day not in actual_dates:
            missing.append(day)
    return missing


def contiguous_ranges(dates: Iterable[date]) -> list[DateRange]:
    """Сжать даты в непрерывные диапазоны."""
    ordered = sorted(set(dates))
    if not ordered:
        return []
    ranges: list[DateRange] = []
    start = end = ordered[0]
    for day in ordered[1:]:
        if day == end + timedelta(days=1):
            end = day
        else:
            ranges.append(DateRange(start, end))
            start = end = day
    ranges.append(DateRange(start, end))
    return ranges


def format_date_ranges(dates: list[date] | tuple[date, ...] | Iterable[date]) -> str:
    """Сжать список дат в диапазоны: 2026-06-01 .. 2026-06-05, 2026-06-10."""
    ranges = contiguous_ranges(dates)
    if not ranges:
        return "—"
    parts: list[str] = []
    for item in ranges:
        if item.start == item.end:
            parts.append(item.start.isoformat())
        else:
            parts.append(f"{item.start.isoformat()} .. {item.end.isoformat()}")
    return ", ".join(parts)


def build_run_gap_reports(coverage: Iterable) -> list[RunGapReport]:
    """
    По списку RunDateCoverage построить отчёты о пропусках внутри заявленного периода.

    `coverage` — iterable объектов с полями run_id, book_id, book_title,
    period_start, period_end, fetched_at, read_dates, value_type.
    """
    reports: list[RunGapReport] = []
    for run in coverage:
        missing = find_missing_days(
            run.period_start, run.period_end, set(run.read_dates)
        )
        fetched = run.fetched_at
        if hasattr(fetched, "isoformat"):
            fetched_at = fetched.isoformat(sep=" ", timespec="seconds")
        else:
            fetched_at = str(fetched)
        reports.append(
            RunGapReport(
                run_id=run.run_id,
                book_id=run.book_id,
                book_title=run.book_title,
                period_start=run.period_start,
                period_end=run.period_end,
                fetched_at=fetched_at,
                expected_days=expected_day_count(run.period_start, run.period_end),
                actual_days=len(run.read_dates),
                missing_days=tuple(missing),
                value_type=getattr(run, "value_type", "hit") or "hit",
            )
        )
    return reports


def classify_day(
    day: date,
    *,
    covered_days: set[date] | frozenset[date],
    claimed_days: set[date] | frozenset[date],
) -> DayCoverageStatus:
    """Статус дня: есть данные / заявлен run'ом без данных / свободен для загрузки."""
    if day in covered_days:
        return "covered"
    if day in claimed_days:
        return "gap_claimed"
    return "gap_open"
