"""Презентация календаря покрытия данных."""

from __future__ import annotations

from calendar import monthcalendar
from datetime import date

from author_today.services.coverage import BookCoverageReport
from author_today.storage.load_gaps import DayCoverageStatus, format_date_ranges

_STATUS_LABEL = {
    "covered": "есть данные",
    "gap_claimed": "заявлен run, данных нет",
    "gap_open": "нет данных (можно загрузить)",
}

_STATUS_COLOR = {
    "covered": "#2e7d32",
    "gap_claimed": "#c62828",
    "gap_open": "#ef6c00",
}

_WEEKDAY_HEADERS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


class CoveragePresenter:
    def metrics(self, report: BookCoverageReport) -> None:
        import streamlit as st

        total = len(report.days)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Дней в окне", total)
        c2.metric("С данными", report.covered_count)
        c3.metric("Открытые пропуски", report.open_gap_count)
        c4.metric("Внутри run", report.claimed_gap_count)

    def legend(self) -> None:
        import streamlit as st

        st.caption(
            "🟩 есть данные · 🟧 нет данных и не заявлены fetch_run "
            "(можно догрузить) · 🟥 заявлены run'ом, но chapter_reads пусты "
            "(нужно удалить run и перезагрузить)"
        )

    def calendar(self, report: BookCoverageReport) -> None:
        import streamlit as st

        by_day = {item.day: item.status for item in report.days}
        months = self._months_in_range(report.period_start, report.period_end)
        for year, month in months:
            st.markdown(f"**{year}-{month:02d}**")
            st.markdown(
                self._month_html(year, month, by_day),
                unsafe_allow_html=True,
            )

    def runs_table(self, report: BookCoverageReport, *, only_gaps: bool) -> None:
        import streamlit as st

        rows = []
        for run in report.run_reports:
            if only_gaps and not run.has_gaps:
                continue
            link = f"?view=run&book_id={run.book_id}&run_id={run.run_id}"
            rows.append(
                {
                    "run_id": run.run_id,
                    "данные": link,
                    "метрика": run.value_type,
                    "период с": run.period_start,
                    "период по": run.period_end,
                    "ожидалось": run.expected_days,
                    "в БД": run.actual_days,
                    "пропусков": len(run.missing_days),
                    "пропуски": format_date_ranges(run.missing_days),
                    "загружено": run.fetched_at,
                }
            )
        if not rows:
            st.info(
                "Нет run'ов с пропусками."
                if only_gaps
                else "По этой книге и метрике fetch_runs нет."
            )
            return
        st.dataframe(
            rows,
            hide_index=True,
            width="stretch",
            column_config={
                "данные": st.column_config.LinkColumn(
                    "данные",
                    help="Открыть chapter_reads этого run",
                    display_text="открыть",
                ),
            },
        )

    def gap_ranges_table(self, report: BookCoverageReport) -> None:
        import streamlit as st

        if report.open_gap_ranges:
            st.markdown("**Открытые пропуски (можно загрузить)**")
            st.dataframe(
                [
                    {
                        "с": r.start,
                        "по": r.end,
                        "дней": r.day_count,
                    }
                    for r in report.open_gap_ranges
                ],
                hide_index=True,
                width="stretch",
            )
        if report.claimed_gap_ranges:
            st.markdown("**Пропуски внутри заявленных run**")
            st.caption(
                "Пересечение с существующим fetch_run блокирует повторную загрузку (§14). "
                "Удалите run на вкладке «Загрузка» и загрузите период заново."
            )
            st.dataframe(
                [
                    {
                        "с": r.start,
                        "по": r.end,
                        "дней": r.day_count,
                    }
                    for r in report.claimed_gap_ranges
                ],
                hide_index=True,
                width="stretch",
            )

    @staticmethod
    def _months_in_range(start: date, end: date) -> list[tuple[int, int]]:
        months: list[tuple[int, int]] = []
        year, month = start.year, start.month
        while (year, month) <= (end.year, end.month):
            months.append((year, month))
            if month == 12:
                year += 1
                month = 1
            else:
                month += 1
        return months

    def _month_html(
        self,
        year: int,
        month: int,
        by_day: dict[date, DayCoverageStatus],
    ) -> str:
        header = "".join(
            f'<th style="padding:4px 6px;text-align:center;">{name}</th>'
            for name in _WEEKDAY_HEADERS
        )
        rows: list[str] = []
        for week in monthcalendar(year, month):
            cells: list[str] = []
            for day_num in week:
                if day_num == 0:
                    cells.append(
                        '<td style="padding:6px;background:#f5f5f5;"></td>'
                    )
                    continue
                day = date(year, month, day_num)
                status = by_day.get(day)
                if status is None:
                    cells.append(
                        f'<td style="padding:6px;text-align:center;color:#9e9e9e;">'
                        f"{day_num}</td>"
                    )
                    continue
                color = _STATUS_COLOR[status]
                title = _STATUS_LABEL[status]
                cells.append(
                    f'<td title="{title}" style="padding:6px;text-align:center;'
                    f'background:{color};color:#fff;border-radius:4px;'
                    f'font-weight:600;">{day_num}</td>'
                )
            rows.append("<tr>" + "".join(cells) + "</tr>")
        return (
            '<table style="border-collapse:separate;border-spacing:3px;'
            'margin-bottom:0.75rem;">'
            f"<thead><tr>{header}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
