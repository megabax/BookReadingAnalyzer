"""Контракт хранилища снимков прочтений (DIP: слои выше зависят от Protocol)."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Protocol

from author_today.domain.models import ReadSnapshot

if TYPE_CHECKING:
    from author_today.domain.sales import SaleSnapshot
    from author_today.storage.mssql_repo import (
        BookLoadInfo,
        BookNote,
        ChapterViewsRow,
        DailyChapterMatrix,
        DeleteRunsPreview,
        DeleteRunsResult,
        FetchRunDetail,
        LoadedSaleRun,
        RunDateCoverage,
        SaleEventRow,
        SaleLoadInfo,
        SalesPeriodReport,
    )


class ReadRepository(Protocol):
    """
    Абстракция поверх конкретной СУБД.

    Сейчас реализация — MS SQL (`MssqlReadRepository`). Новая БД = новый класс
    с теми же методами + ветка в `get_repository()`.
    """

    def ensure_schema(self) -> None:
        """Создать таблицы, если их ещё нет."""

    def save_snapshot(self, snapshot: ReadSnapshot) -> int:
        """Сохранить снимок; вернуть run_id."""

    def save_sale_snapshot(self, snapshot: SaleSnapshot) -> int:
        """Сохранить снимок продаж; вернуть sale_runs.id."""

    def list_sale_runs(self, book_id: int, *, limit: int = 50) -> list[LoadedSaleRun]:
        """Последние sale_runs книги."""

    def get_sale_load_info(self, book_id: int, *, limit: int = 50) -> SaleLoadInfo:
        """sale_runs + диапазон дат продаж."""

    def list_sale_events_for_run(self, book_id: int, run_id: int) -> list[SaleEventRow]:
        """События одного sale_run."""

    def load_sales_period_report(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
    ) -> SalesPeriodReport:
        """Продажи книги за период (по processed_at)."""

    def list_runs(self, book_id: int, *, limit: int = 20) -> list[dict]:
        """Последние загрузки книги (от новых к старым)."""

    def list_overlapping_runs(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
        value_types: tuple[str, ...] | list[str],
    ) -> list:
        """fetch_runs с пересечением периода и совпадением value_type."""

    def list_overlapping_sale_runs(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
    ) -> list:
        """sale_runs с пересечением заявленного периода."""

    def get_book_load_info(
        self,
        book_id: int,
        *,
        limit: int = 50,
        value_type: str = "hit",
    ) -> BookLoadInfo:
        """Загрузки + фактический диапазон read_date."""

    def list_run_date_coverage(self, book_id: int | None = None) -> list[RunDateCoverage]:
        """Покрытие дней chapter_reads по run'ам."""

    def list_books(self) -> list[dict]:
        """Книги из каталога БД."""

    def update_book_title(self, book_id: int, title: str | None) -> bool:
        """Обновить `dbo.books.title`. Пустой title → NULL. False, если книги нет."""

    def list_book_notes(
        self,
        book_id: int,
        *,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[BookNote]:
        """Заметки книги (по возрастанию note_date)."""

    def create_book_note(self, book_id: int, note_date: date, body: str) -> BookNote:
        """Создать заметку; при необходимости создать строку в dbo.books."""

    def update_book_note(
        self,
        book_id: int,
        note_id: int,
        *,
        note_date: date,
        body: str,
    ) -> BookNote | None:
        """Обновить заметку. None, если не найдена для этой книги."""

    def delete_book_note(self, book_id: int, note_id: int) -> bool:
        """Удалить заметку. False, если не найдена."""

    def get_fetch_run_detail(self, book_id: int, run_id: int) -> FetchRunDetail | None:
        """Один fetch_run + chapter_reads (порядок глав, затем даты). None если run не найден."""

    def load_snapshot(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
        *,
        value_type: str = "hit",
    ) -> ReadSnapshot:
        """Собрать ReadSnapshot из chapter_reads за период (одна метрика)."""

    def aggregate_chapter_views(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
        *,
        value_type: str = "hit",
    ) -> list[ChapterViewsRow]:
        """Сумма metric_value по главам за период."""

    def daily_chapter_matrix(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
        *,
        value_type: str = "hit",
    ) -> DailyChapterMatrix:
        """Матрица день → глава → (имя, metric_value)."""

    def preview_delete_runs_by_fetched_at(
        self,
        book_id: int,
        fetched_from: datetime,
        fetched_to: datetime,
    ) -> DeleteRunsPreview: ...

    def preview_delete_runs_by_period(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
    ) -> DeleteRunsPreview: ...

    def delete_runs_by_fetched_at(
        self,
        book_id: int,
        fetched_from: datetime,
        fetched_to: datetime,
    ) -> DeleteRunsResult: ...

    def delete_runs_by_period(
        self,
        book_id: int,
        period_start: date,
        period_end: date,
    ) -> DeleteRunsResult: ...

    def preview_delete_run(self, book_id: int, run_id: int) -> DeleteRunsPreview: ...

    def delete_run(self, book_id: int, run_id: int) -> DeleteRunsResult: ...
