"""Вкладка «Воронка»."""

from __future__ import annotations

import streamlit as st

from author_today.analyze.formatting import pct_column_label
from author_today.analyze.funnel import find_funnel_drop_points
from author_today.domain.value_types import (
    metric_column_label,
    metric_report_caption,
    uses_sum_aggregation,
)
from author_today.errors import AuthorTodayError
from author_today.services.books import load_book_catalog
from author_today.services.notes import list_book_notes
from author_today.ui.base import Page
from author_today.ui.cache import ReportCache
from author_today.ui.components.book_notes import BookNotesPanel
from author_today.ui.components.book_picker import BookPicker
from author_today.ui.components.value_type_picker import pick_value_type
from author_today.ui.presenters.funnel import (
    FunnelChart,
    FunnelPresenter,
    render_drop_summary,
)
from author_today.ui.presenters.notes_highlight import (
    NotesHighlight,
    notes_in_period,
    notes_timeline_frame,
)
from config.settings import Settings


class FunnelPage(Page):
    """
    Вкладка «Воронка»: период, метрика, график/таблица дочитывания, заметки.

    Оркестрирует UI и не считает аналитику сама — данные берёт из ReportCache,
    таблицу/график/заметки отдаёт презентерам и панелям.

    Паттерны:
    - Page Object / Strategy — реализует абстракцию Page (взаимозаменяемая вкладка).
    - DIP ( Dependency Inversion Principle) — зависимости (BookPicker, ReportCache, презентеры) внедряются снаружи.
    - SRP (Single Responsibility Principle) — страница только собирает экран, без SQL и формул воронки.
    """

    def __init__(
        self,
        settings: Settings,
        book_picker: BookPicker,
        cache: ReportCache,
        presenter: FunnelPresenter | None = None,
        chart: FunnelChart | None = None,
        notes_panel: BookNotesPanel | None = None,
        notes_highlight: NotesHighlight | None = None,
    ) -> None:
        self._settings = settings
        self._book_picker = book_picker
        self._cache = cache
        self._presenter = presenter or FunnelPresenter()
        self._chart = chart or FunnelChart()
        self._notes_panel = notes_panel or BookNotesPanel(settings)
        self._notes_highlight = notes_highlight or NotesHighlight()

    @property
    def title(self) -> str:
        return "Воронка"

    def render(self) -> None:
        st.subheader("Воронка дочитываний")
        st.caption(
            "Агрегат метрики по главам за период из MS SQL; "
            "% от базовой главы и % от предыдущей."
        )

        if not self._settings.has_mssql():
            st.warning("Настройте MS SQL в `.env` — отчёт строится из `chapter_reads`.")
            return

        catalog = load_book_catalog(self._settings)
        book_id = self._book_picker.pick(catalog, key_prefix="funnel")
        self._notes_panel.render(book_id, key_prefix="funnel_notes")
        value_type = pick_value_type(key="funnel_value_type")
        value_label = metric_column_label(value_type)

        col_start, col_end = st.columns(2)
        with col_start:
            period_start = st.date_input(
                "Начало периода",
                value=self._settings.default_period_start,
                key="funnel_period_start",
            )
        with col_end:
            period_end = st.date_input(
                "Конец периода",
                value=self._settings.default_period_end,
                key="funnel_period_end",
            )

        with st.expander("Параметры воронки", expanded=False):
            skip_book_page = st.checkbox(
                "Исключить «Страница книги»",
                value=True,
                key="funnel_skip_book_page",
                help="Как флаг --skip-book-page в CLI.",
            )
            use_custom_base = st.checkbox(
                "База 100% — не первая глава воронки",
                value=False,
                key="funnel_use_custom_base",
            )
            baseline_chapter_order: int | None = None
            if use_custom_base:
                baseline_chapter_order = int(
                    st.number_input(
                        "chapter_order базовой главы (как на сайте)",
                        min_value=1,
                        value=2,
                        step=1,
                        key="funnel_base_order",
                        help="Аналог --base-order в scripts/report_funnel.py",
                    )
                )

        build = st.button("Построить воронку", type="primary", key="funnel_build")
        if st.button("Сбросить кэш отчёта", key="funnel_clear_cache"):
            self._cache.clear_all()
            st.toast("Кэш отчётов очищен")

        if not build:
            return

        if period_start > period_end:
            st.error("Начало периода не может быть позже конца.")
            return

        try:
            with st.spinner("Загрузка данных из MS SQL…"):
                steps = self._cache.funnel_steps(
                    book_id,
                    period_start,
                    period_end,
                    skip_book_page=skip_book_page,
                    baseline_chapter_order=baseline_chapter_order,
                    value_type=value_type,
                )
                period_notes = list_book_notes(
                    self._settings,
                    book_id,
                    date_from=period_start,
                    date_to=period_end,
                )
        except AuthorTodayError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"Ошибка построения воронки: {exc}")
            return

        if not steps:
            st.warning(
                "Нет данных за выбранный период и метрику. "
                "Загрузите статистику на вкладке «Загрузка»."
            )
            return

        pct_col = pct_column_label(baseline_chapter_order)
        baseline_step = (
            next(
                (s for s in steps if s.site_chapter_order == baseline_chapter_order),
                None,
            )
            if baseline_chapter_order is not None
            else steps[0]
        )
        drops = find_funnel_drop_points(steps, top_n=3)
        drop_nums = drops.highlighted_step_nums
        period_notes = notes_in_period(period_notes, period_start, period_end)

        st.success(
            f"book_id={book_id}, {period_start} — {period_end} · "
            f"{value_type} · шагов: {len(steps)}"
        )
        m1, m2, m3 = st.columns(3)
        m1.metric("Шагов воронки", len(steps))
        if baseline_step:
            m2.metric(
                f"База ({value_label.lower()})",
                baseline_step.total_views,
                help=baseline_step.chapter_name,
            )
        m3.metric(
            "Последняя глава, % от базы",
            f"{steps[-1].pct_of_first:.1f}%",
        )

        render_drop_summary(drops)

        st.markdown(f"**{pct_col}** по шагам воронки")
        self._chart.render(steps, y_title=pct_col, drop_step_nums=drop_nums)

        self._notes_highlight.render_timeline(
            [notes_timeline_frame(period_notes, period_label="период")],
            domain_start=period_start,
            domain_end=period_end,
        )
        self._notes_highlight.render_table(period_notes)

        table_df = self._presenter.dataframe(
            steps,
            baseline_chapter_order=baseline_chapter_order,
            drop_step_nums=drop_nums,
            value_type=value_type,
        )
        if drop_nums:
            st.dataframe(
                self._presenter.style_drop_rows(table_df, drop_nums),
                width="stretch",
            )
        else:
            st.dataframe(
                table_df,
                hide_index=True,
                width="stretch",
                column_config={
                    "% от пред.": st.column_config.NumberColumn(format="%.1f"),
                    pct_col: st.column_config.NumberColumn(format="%.1f"),
                },
            )

        st.download_button(
            "Скачать CSV",
            data=self._presenter.csv_bytes(
                steps,
                baseline_chapter_order=baseline_chapter_order,
                value_type=value_type,
            ),
            file_name=self._presenter.csv_filename(book_id, period_start, period_end),
            mime="text/csv",
            key="funnel_download_csv",
        )

        dup_note = (
            "Повторные загрузки той же метрики суммируются в БД."
            if uses_sum_aggregation(value_type)
            else "Для avgTime дубли run искажают AVG — лучше один run на период."
        )
        st.caption(
            "Красные треугольники и подсветка строк — топ провалов "
            "(падение % от предыдущей главы и/или % от базы к предыдущему шагу). "
            "Красные ромбы на шкале дат — заметки в периоде. "
            f"{metric_report_caption(value_type)} {dup_note}"
        )
