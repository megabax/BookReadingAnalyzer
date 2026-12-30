"""Вкладка «Покрытие» — календарь дней chapter_reads и пропуски."""

from __future__ import annotations

from datetime import date

import streamlit as st

from author_today.domain.value_types import (
    DEFAULT_VALUE_TYPE,
    VALUE_TYPE_LABELS,
    VALUE_TYPE_ORDER,
)
from author_today.errors import AuthorTodayError
from author_today.services.books import load_book_catalog, load_book_data_info
from author_today.services.coverage import load_book_coverage
from author_today.services.fetch import FetchJob, register_job
from author_today.services.fetch_guard import assert_no_overlapping_reads
from author_today.ui.base import Page
from author_today.ui.components.book_picker import BookPicker
from author_today.ui.components.fetch_status import (
    bind_job,
    clear_job_binding,
    resolve_job,
)
from author_today.ui.presenters.coverage import CoveragePresenter
from config.settings import Settings


class CoveragePage(Page):
    """Календарь покрытия данных по книге и метрике; догрузка открытых пропусков."""

    def __init__(
        self,
        settings: Settings,
        book_picker: BookPicker,
        presenter: CoveragePresenter | None = None,
    ) -> None:
        self._settings = settings
        self._book_picker = book_picker
        self._presenter = presenter or CoveragePresenter()

    @property
    def title(self) -> str:
        return "Покрытие"

    def render(self) -> None:
        st.subheader("Календарь покрытия")
        st.caption(
            "Какие дни есть в `chapter_reads` для выбранной метрики, "
            "где пропуски внутри заявленных `fetch_runs` и где можно догрузить."
        )

        if not self._settings.has_mssql():
            st.warning("Настройте MS SQL в `.env`.")
            return

        catalog = load_book_catalog(self._settings)
        book_id = self._book_picker.pick(catalog, key_prefix="coverage")

        value_type = st.selectbox(
            "Метрика",
            options=list(VALUE_TYPE_ORDER),
            index=VALUE_TYPE_ORDER.index(DEFAULT_VALUE_TYPE),
            format_func=lambda v: VALUE_TYPE_LABELS.get(v, v),
            key="coverage_value_type",
        )

        default_start, default_end = self._default_period(book_id)
        col_start, col_end = st.columns(2)
        with col_start:
            period_start = st.date_input(
                "Начало периода",
                value=default_start,
                key="coverage_period_start",
            )
        with col_end:
            period_end = st.date_input(
                "Конец периода",
                value=default_end,
                key="coverage_period_end",
            )

        if period_start > period_end:
            st.error("Начало периода не может быть позже конца.")
            return

        only_gaps = st.checkbox(
            "В таблице run — только с пропусками",
            value=True,
            key="coverage_only_gaps",
        )

        try:
            report = load_book_coverage(
                self._settings,
                book_id,
                period_start,
                period_end,
                value_type=value_type,
            )
        except (AuthorTodayError, ValueError) as exc:
            st.error(str(exc))
            return

        self._presenter.metrics(report)
        self._presenter.legend()
        self._presenter.calendar(report)

        st.markdown("### Пропуски")
        self._presenter.gap_ranges_table(report)
        self._render_load_open_gaps(report)

        st.markdown("### Fetch runs")
        self._presenter.runs_table(report, only_gaps=only_gaps)

    def _default_period(self, book_id: int) -> tuple[date, date]:
        info = load_book_data_info(self._settings, book_id)
        if info is not None and info.read_date_min and info.read_date_max:
            return info.read_date_min, info.read_date_max
        return self._settings.default_period_start, self._settings.default_period_end

    def _render_load_open_gaps(self, report) -> None:
        if not report.open_gap_ranges:
            if report.claimed_gap_count:
                st.info(
                    "Открытых пропусков нет: все дыры лежат внутри уже заявленных "
                    "fetch_runs. Удалите проблемный run и загрузите период заново."
                )
            return

        options = {
            f"{r.start.isoformat()} — {r.end.isoformat()} ({r.day_count} дн.)": r
            for r in report.open_gap_ranges
        }
        selected_label = st.selectbox(
            "Диапазон для догрузки",
            options=list(options.keys()),
            key="coverage_gap_range",
        )
        selected = options[selected_label]

        col_a, col_b = st.columns(2)
        with col_a:
            save_mssql = st.checkbox(
                "Сохранить в MS SQL",
                value=True,
                key="coverage_save_mssql",
            )
        with col_b:
            wait_login = st.number_input(
                "Пауза ручного входа, с",
                min_value=0,
                value=int(self._settings.wait_login_seconds or 0),
                step=30,
                key="coverage_wait_login",
            )

        if st.button("Загрузить выбранный пропуск", key="coverage_load_gap"):
            self._start_gap_fetch(
                book_id=report.book_id,
                period_start=selected.start,
                period_end=selected.end,
                value_type=report.value_type,
                save_mssql=save_mssql,
                wait_login_seconds=int(wait_login),
            )

    def _start_gap_fetch(
        self,
        *,
        book_id: int,
        period_start: date,
        period_end: date,
        value_type: str,
        save_mssql: bool,
        wait_login_seconds: int,
    ) -> None:
        if not save_mssql:
            st.error("Для догрузки в покрытие нужно сохранение в MS SQL.")
            return

        existing = resolve_job()
        if existing is not None and existing.snapshot().is_active:
            st.warning("Уже есть активная загрузка. Дождитесь завершения или отмените её.")
            return

        try:
            assert_no_overlapping_reads(
                self._settings,
                book_id,
                period_start,
                period_end,
                (value_type,),
            )
        except AuthorTodayError as exc:
            st.error(str(exc))
            return

        job = register_job(
            FetchJob(
                self._settings,
                book_id,
                period_start,
                period_end,
                save_mssql=True,
                save_raw=False,
                wait_login_seconds=wait_login_seconds,
                value_types=(value_type,),
                mode="reads",
            )
        )
        bind_job(job)
        try:
            job.start()
        except AuthorTodayError as exc:
            job.dismiss()
            clear_job_binding()
            st.error(str(exc))
            return
        st.toast(f"Догрузка {period_start} — {period_end} запущена")
        st.rerun()
