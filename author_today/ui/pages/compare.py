"""Вкладка «Сравнение периодов»."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from author_today.domain.value_types import metric_column_label, metric_report_caption
from author_today.errors import AuthorTodayError
from author_today.services.books import load_book_catalog
from author_today.services.notes import list_book_notes
from author_today.ui.base import Page
from author_today.ui.cache import ReportCache
from author_today.ui.components.book_notes import BookNotesPanel
from author_today.ui.components.book_picker import BookPicker
from author_today.ui.components.value_type_picker import pick_value_type
from author_today.ui.presenters.compare import CompareChart, ComparePresenter
from author_today.ui.presenters.notes_highlight import (
    NotesHighlight,
    notes_in_period,
    notes_timeline_frame,
)
from config.settings import Settings


class ComparePage(Page):
    """Экран сравнения двух периодов."""

    def __init__(
        self,
        settings: Settings,
        book_picker: BookPicker,
        cache: ReportCache,
        presenter: ComparePresenter | None = None,
        chart: CompareChart | None = None,
        notes_panel: BookNotesPanel | None = None,
        notes_highlight: NotesHighlight | None = None,
    ) -> None:
        self._settings = settings
        self._book_picker = book_picker
        self._cache = cache
        self._presenter = presenter or ComparePresenter()
        self._chart = chart or CompareChart()
        self._notes_panel = notes_panel or BookNotesPanel(settings)
        self._notes_highlight = notes_highlight or NotesHighlight()

    @property
    def title(self) -> str:
        return "Сравнение периодов"

    def render(self) -> None:
        st.subheader("Сравнение двух периодов")
        st.caption(
            "По каждому дню: % главы от базовой. По периоду — среднее μ и σ по дням; "
            "p-value — Welch t-test (двусторонний)."
        )

        if not self._settings.has_mssql():
            st.warning("Настройте MS SQL в `.env` — отчёт строится из `chapter_reads`.")
            return

        catalog = load_book_catalog(self._settings)
        book_id = self._book_picker.pick(catalog, key_prefix="compare")
        self._notes_panel.render(book_id, key_prefix="compare_notes")
        value_type = pick_value_type(key="compare_value_type")
        value_label = metric_column_label(value_type)

        default_b_start, default_b_end = self._default_period_b()
        st.markdown("**Период A**")
        col_a1, col_a2 = st.columns(2)
        with col_a1:
            period_a_start = st.date_input(
                "A: начало",
                value=self._settings.default_period_start,
                key="compare_a_start",
            )
        with col_a2:
            period_a_end = st.date_input(
                "A: конец",
                value=self._settings.default_period_end,
                key="compare_a_end",
            )

        st.markdown("**Период B**")
        col_b1, col_b2 = st.columns(2)
        with col_b1:
            period_b_start = st.date_input(
                "B: начало",
                value=default_b_start,
                key="compare_b_start",
            )
        with col_b2:
            period_b_end = st.date_input(
                "B: конец",
                value=default_b_end,
                key="compare_b_end",
            )

        with st.expander("Параметры сравнения", expanded=False):
            skip_book_page = st.checkbox(
                "Исключить «Страница книги»",
                value=True,
                key="compare_skip_book_page",
            )
            base_order = int(
                st.number_input(
                    "chapter_order базовой главы (100% для дневных долей)",
                    min_value=1,
                    value=2,
                    step=1,
                    key="compare_base_order",
                    help="Аналог --base-order в scripts/report_funnel_compare.py",
                )
            )

        build = st.button("Сравнить периоды", type="primary", key="compare_build")
        if st.button("Сбросить кэш сравнения", key="compare_clear_cache"):
            self._cache.clear_compare()
            st.toast("Кэш сравнения очищен")

        if not build:
            return

        if period_a_start > period_a_end:
            st.error("Период A: начало не может быть позже конца.")
            return
        if period_b_start > period_b_end:
            st.error("Период B: начало не может быть позже конца.")
            return

        span_start = min(period_a_start, period_b_start)
        span_end = max(period_a_end, period_b_end)
        try:
            with st.spinner("Загрузка данных из MS SQL…"):
                report = self._cache.funnel_compare(
                    book_id,
                    period_a_start,
                    period_a_end,
                    period_b_start,
                    period_b_end,
                    baseline_chapter_order=base_order,
                    skip_book_page=skip_book_page,
                    value_type=value_type,
                )
                all_notes = list_book_notes(
                    self._settings,
                    book_id,
                    date_from=span_start,
                    date_to=span_end,
                )
        except AuthorTodayError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"Ошибка сравнения: {exc}")
            return

        if not report.rows:
            st.warning(
                "Нет данных для сравнения по выбранной метрике. "
                "Загрузите оба периода на вкладке «Загрузка»."
            )
            return

        notes_a = notes_in_period(all_notes, period_a_start, period_a_end)
        notes_b = notes_in_period(all_notes, period_b_start, period_b_end)
        # Заметка в обоих периодах (редко) — показываем в обоих рядах timeline.
        period_by_id: dict[int, str] = {}
        for note in notes_a:
            period_by_id[note.note_id] = "A"
        for note in notes_b:
            period_by_id[note.note_id] = (
                "A+B" if note.note_id in period_by_id else "B"
            )
        combined_notes = list(
            {n.note_id: n for n in (*notes_a, *notes_b)}.values()
        )

        sig_count = sum(
            1 for row in report.rows if row.p_value is not None and row.p_value < 0.05
        )
        st.success(
            f"book_id={book_id} · {value_type} · база: гл.{report.baseline_chapter_order} · "
            f"A: {report.period_a_start} — {report.period_a_end} · "
            f"B: {report.period_b_start} — {report.period_b_end}"
        )
        m1, m2, m3 = st.columns(3)
        m1.metric("Глав в сравнении", len(report.rows))
        m2.metric("Значимых (p<0.05)", sig_count)
        m3.metric("База chapter_order", report.baseline_chapter_order)

        st.markdown("**μ (% от базы) по главам: период A vs B**")
        self._chart.render(report)

        self._notes_highlight.render_timeline(
            [
                notes_timeline_frame(notes_a, period_label="A"),
                notes_timeline_frame(notes_b, period_label="B"),
            ],
            domain_start=span_start,
            domain_end=span_end,
            title="Заметки на шкале периодов A / B",
        )
        self._notes_highlight.render_table(
            combined_notes,
            empty_message="В периодах A и B заметок нет.",
            period_column="период",
            period_by_note_id=period_by_id,
        )

        table_df = self._presenter.dataframe(report)
        st.dataframe(
            table_df.drop(columns=["p<0.05"]),
            hide_index=True,
            width="stretch",
            column_config={
                "μ A": st.column_config.NumberColumn(format="%.2f"),
                "σ A": st.column_config.NumberColumn(format="%.2f"),
                "μ B": st.column_config.NumberColumn(format="%.2f"),
                "σ B": st.column_config.NumberColumn(format="%.2f"),
                "Δμ B−A": st.column_config.NumberColumn(format="%.2f"),
                "p-value": st.column_config.NumberColumn(format="%.4f"),
            },
        )

        if sig_count:
            st.info(
                f"Статистически значимые главы (p<0.05): {sig_count}. "
                "См. таблицу и CSV."
            )

        st.download_button(
            "Скачать CSV",
            data=self._presenter.csv_bytes(report),
            file_name=self._presenter.csv_filename(report),
            mime="text/csv",
            key="compare_download_csv",
        )

        st.caption(
            f"Для каждого дня: % = {value_label.lower()}_главы / "
            f"{value_label.lower()}_базы × 100. "
            f"σ — несмещённое s по дням. Дни с нулевой базой пропускаются. "
            "Красные/оранжевые маркеры — заметки в периодах A и B. "
            f"{metric_report_caption(value_type)}"
        )

    def _default_period_b(self) -> tuple[date, date]:
        """Месяц перед дефолтным периодом A."""
        prev_start = self._settings.default_period_start
        period_b_end = prev_start - timedelta(days=1)
        period_b_start = period_b_end.replace(day=1)
        return period_b_start, period_b_end
