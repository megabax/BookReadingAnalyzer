"""Тесты поиска пропусков дней в загрузках."""

from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace

from author_today.storage.load_gaps import (
    classify_day,
    contiguous_ranges,
    find_missing_days,
    format_date_ranges,
    build_run_gap_reports,
)


def test_find_missing_days_tail_gap():
    missing = find_missing_days(
        date(2026, 6, 1),
        date(2026, 6, 5),
        {date(2026, 6, 4), date(2026, 6, 5)},
    )
    assert missing == [date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)]


def test_format_date_ranges_merges_contiguous():
    text = format_date_ranges(
        [
            date(2026, 6, 1),
            date(2026, 6, 2),
            date(2026, 6, 5),
        ]
    )
    assert text == "2026-06-01 .. 2026-06-02, 2026-06-05"


def test_contiguous_ranges():
    ranges = contiguous_ranges(
        [date(2026, 7, 1), date(2026, 7, 2), date(2026, 7, 10)]
    )
    assert len(ranges) == 2
    assert ranges[0].start == date(2026, 7, 1)
    assert ranges[0].end == date(2026, 7, 2)
    assert ranges[0].day_count == 2
    assert ranges[1].start == date(2026, 7, 10)
    assert ranges[1].day_count == 1


def test_classify_day():
    covered = {date(2026, 7, 1)}
    claimed = {date(2026, 7, 1), date(2026, 7, 2)}
    assert classify_day(date(2026, 7, 1), covered_days=covered, claimed_days=claimed) == "covered"
    assert classify_day(date(2026, 7, 2), covered_days=covered, claimed_days=claimed) == "gap_claimed"
    assert classify_day(date(2026, 7, 3), covered_days=covered, claimed_days=claimed) == "gap_open"


def test_build_run_gap_reports():
    coverage = [
        SimpleNamespace(
            run_id=10,
            book_id=1,
            book_title="Book",
            period_start=date(2026, 6, 1),
            period_end=date(2026, 6, 3),
            fetched_at=datetime(2026, 7, 1, 12, 0, 0),
            read_dates=frozenset({date(2026, 6, 1), date(2026, 6, 3)}),
            value_type="hit",
        )
    ]
    reports = build_run_gap_reports(coverage)
    assert len(reports) == 1
    assert reports[0].has_gaps
    assert reports[0].missing_days == (date(2026, 6, 2),)
    assert reports[0].expected_days == 3
    assert reports[0].actual_days == 2
    assert reports[0].value_type == "hit"
