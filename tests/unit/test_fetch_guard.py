"""Unit-тесты защиты от дублирующей загрузки (§14)."""

from __future__ import annotations

from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest

from author_today.errors import DuplicateFetchError
from author_today.services.fetch_guard import (
    assert_no_overlapping_reads,
    assert_no_overlapping_sales,
)
from author_today.storage.mssql_repo import (
    LoadedSaleRun,
    MssqlReadRepository,
    OverlappingRun,
)
from config.settings import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        mssql_server="localhost",
        mssql_database="AuthorToday",
        mssql_user="sa",
        mssql_password="secret",
    )


@pytest.fixture
def repo(settings: Settings) -> MssqlReadRepository:
    return MssqlReadRepository(settings)


def _mock_connect(rows: list) -> tuple[MagicMock, MagicMock]:
    cursor = MagicMock()
    cursor.fetchall.return_value = rows
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


@patch("author_today.storage.mssql_repo.connect")
def test_list_overlapping_runs_query(mock_connect_fn, repo: MssqlReadRepository):
    conn, cursor = _mock_connect(
        [
            (
                42,
                date(2026, 7, 1),
                date(2026, 7, 31),
                datetime(2026, 8, 1, 12, 0, 0),
                "hit",
            )
        ]
    )
    mock_connect_fn.return_value.__enter__.return_value = conn

    overlaps = repo.list_overlapping_runs(
        323389,
        date(2026, 7, 15),
        date(2026, 8, 15),
        ("hit", "time"),
    )

    assert len(overlaps) == 1
    assert overlaps[0].run_id == 42
    assert overlaps[0].value_type == "hit"
    sql = cursor.execute.call_args.args[0]
    assert "period_start <= ?" in sql
    assert "period_end >= ?" in sql
    assert "value_type IN" in sql
    params = cursor.execute.call_args.args[1]
    assert params[0] == 323389
    assert "hit" in params
    assert "time" in params
    assert params[-2] == date(2026, 8, 15)
    assert params[-1] == date(2026, 7, 15)


@patch("author_today.storage.mssql_repo.connect")
def test_list_overlapping_runs_empty(mock_connect_fn, repo: MssqlReadRepository):
    conn, _cursor = _mock_connect([])
    mock_connect_fn.return_value.__enter__.return_value = conn

    overlaps = repo.list_overlapping_runs(
        1, date(2026, 1, 1), date(2026, 1, 31), ("hit",)
    )
    assert overlaps == []


@patch("author_today.services.fetch_guard.MssqlReadRepository")
def test_assert_reads_raises_on_overlap(mock_repo_cls, settings: Settings):
    mock_repo_cls.return_value.list_overlapping_runs.return_value = [
        OverlappingRun(
            run_id=42,
            period_start=date(2026, 7, 1),
            period_end=date(2026, 7, 31),
            fetched_at=datetime(2026, 8, 1, 12, 0, 0),
            value_type="hit",
        )
    ]

    with pytest.raises(DuplicateFetchError) as exc_info:
        assert_no_overlapping_reads(
            settings,
            323389,
            date(2026, 7, 1),
            date(2026, 7, 31),
            ("hit",),
        )

    msg = str(exc_info.value)
    assert "run_id=42" in msg
    assert "hit" in msg
    assert "2026-07-01" in msg


@patch("author_today.services.fetch_guard.MssqlReadRepository")
def test_assert_reads_ok_when_empty(mock_repo_cls, settings: Settings):
    mock_repo_cls.return_value.list_overlapping_runs.return_value = []
    assert_no_overlapping_reads(
        settings,
        323389,
        date(2026, 7, 1),
        date(2026, 7, 31),
        ("hit", "time"),
    )


@patch("author_today.services.fetch_guard.MssqlReadRepository")
def test_assert_reads_passes_all_metrics(mock_repo_cls, settings: Settings):
    mock_repo_cls.return_value.list_overlapping_runs.return_value = []
    assert_no_overlapping_reads(
        settings,
        1,
        date(2026, 1, 1),
        date(2026, 1, 31),
        ("time", "hit", "avgTime"),
    )
    call_kwargs = mock_repo_cls.return_value.list_overlapping_runs.call_args
    metrics = call_kwargs.args[3]
    assert metrics == ("hit", "time", "avgTime")


@patch("author_today.services.fetch_guard.MssqlReadRepository")
def test_assert_sales_raises_on_overlap(mock_repo_cls, settings: Settings):
    mock_repo_cls.return_value.list_overlapping_sale_runs.return_value = [
        LoadedSaleRun(
            run_id=7,
            period_start=date(2026, 6, 1),
            period_end=date(2026, 6, 30),
            fetched_at=datetime(2026, 7, 1, 10, 0, 0),
            events_count=3,
        )
    ]

    with pytest.raises(DuplicateFetchError) as exc_info:
        assert_no_overlapping_sales(
            settings, 323389, date(2026, 6, 15), date(2026, 7, 15)
        )

    assert "run_id=7" in str(exc_info.value)
    assert "продаж" in str(exc_info.value).lower()


@patch("author_today.services.fetch_guard.MssqlReadRepository")
def test_assert_sales_ok_when_empty(mock_repo_cls, settings: Settings):
    mock_repo_cls.return_value.list_overlapping_sale_runs.return_value = []
    assert_no_overlapping_sales(
        settings, 323389, date(2026, 6, 1), date(2026, 6, 30)
    )


def test_assert_reads_requires_mssql():
    from author_today.errors import ConfigError

    bare = Settings()
    with pytest.raises(ConfigError):
        assert_no_overlapping_reads(
            bare, 1, date(2026, 1, 1), date(2026, 1, 31), ("hit",)
        )
