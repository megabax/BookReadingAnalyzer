"""Unit-тесты сервиса покрытия (§2)."""

from __future__ import annotations

from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest

from author_today.services.coverage import load_book_coverage
from author_today.storage.mssql_repo import RunDateCoverage
from config.settings import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        mssql_server="localhost",
        mssql_database="AuthorToday",
        mssql_user="sa",
        mssql_password="secret",
    )


@patch("author_today.services.coverage.get_repository")
def test_load_book_coverage_classifies_days(mock_get_repo, settings: Settings):
    mock_repo = MagicMock()
    mock_get_repo.return_value = mock_repo
    mock_repo.list_run_date_coverage.return_value = [
        RunDateCoverage(
            run_id=1,
            book_id=323389,
            book_title="X",
            period_start=date(2026, 7, 1),
            period_end=date(2026, 7, 5),
            fetched_at=datetime(2026, 8, 1, 12, 0, 0),
            read_dates=frozenset(
                {date(2026, 7, 1), date(2026, 7, 2), date(2026, 7, 4)}
            ),
            value_type="hit",
        ),
        RunDateCoverage(
            run_id=2,
            book_id=323389,
            book_title="X",
            period_start=date(2026, 8, 1),
            period_end=date(2026, 8, 2),
            fetched_at=datetime(2026, 8, 3, 12, 0, 0),
            read_dates=frozenset({date(2026, 8, 1), date(2026, 8, 2)}),
            value_type="time",
        ),
    ]

    report = load_book_coverage(
        settings,
        323389,
        date(2026, 7, 1),
        date(2026, 7, 10),
        value_type="hit",
    )

    assert report.value_type == "hit"
    assert report.covered_count == 3
    # 3 missing inside claimed July 1-5 (day 3 and 5) + open July 6-10
    assert report.claimed_gap_count == 2
    assert report.open_gap_count == 5
    assert len(report.open_gap_ranges) == 1
    assert report.open_gap_ranges[0].start == date(2026, 7, 6)
    assert report.open_gap_ranges[0].end == date(2026, 7, 10)
    assert len(report.run_reports) == 1
    assert report.run_reports[0].run_id == 1
