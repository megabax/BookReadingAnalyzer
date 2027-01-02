"""Подсветка заметок на отчётах (воронка / сравнение / тренд)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from author_today.storage.mssql_repo import BookNote


def notes_in_period(
    notes: list[BookNote],
    period_start: date,
    period_end: date,
) -> list[BookNote]:
    """Заметки с note_date внутри [period_start, period_end]."""
    return [
        note
        for note in notes
        if period_start <= note.note_date <= period_end
    ]


def notes_timeline_frame(
    notes: list[BookNote],
    *,
    period_label: str = "",
) -> pd.DataFrame:
    """Строки для Altair timeline: дата, текст, период."""
    if not notes:
        return pd.DataFrame(columns=["note_date", "body", "period", "label"])
    rows = []
    for note in sorted(notes, key=lambda n: (n.note_date, n.note_id)):
        rows.append(
            {
                "note_date": note.note_date,
                "body": note.body,
                "period": period_label or "—",
                "label": f"{note.note_date.isoformat()}: {note.body}",
            }
        )
    return pd.DataFrame(rows)


class NotesHighlight:
    """
    Отрисовка заметок на отчётах (воронка / сравнение).

    Ничего не хранит и не ходит в БД: на вход уже готовый список заметок
    (или dataframe для шкалы). Рисует таблицу и timeline с маркерами по датам.
    """

    def render_table(
        self,
        notes: list[BookNote],
        *,
        empty_message: str = "В выбранном периоде заметок нет.",
        period_column: str | None = None,
        period_by_note_id: dict[int, str] | None = None,
    ) -> None:
        import streamlit as st # Чтобы модуль можно было импортировать и тестировать без установленного Streamlit.

        if not notes:
            st.caption(empty_message)
            return

        st.caption(
            f"Заметки в периоде ({len(notes)}): контекст для интерпретации отчёта."
        )
        rows = []
        for note in sorted(notes, key=lambda n: (n.note_date, n.note_id)):
            row = {
                "дата": note.note_date,
                "текст": note.body,
            }
            if period_column and period_by_note_id is not None:
                row[period_column] = period_by_note_id.get(note.note_id, "")
            rows.append(row)
        st.dataframe(rows, hide_index=True, width="stretch")

    def render_timeline(
        self,
        frames: list[pd.DataFrame],
        *,
        domain_start: date,
        domain_end: date,
        title: str = "Заметки на шкале периода",
    ) -> None:
        """Красные маркеры по датам; несколько frame — разные периоды (A/B)."""
        import altair as alt
        import streamlit as st

        parts = [frame for frame in frames if frame is not None and not frame.empty]
        if not parts:
            return

        chart_df = pd.concat(parts, ignore_index=True)
        st.markdown(f"**{title}**")
        multi = int(chart_df["period"].nunique()) > 1
        x_enc = alt.X(
            "note_date:T",
            title="Дата",
            scale=alt.Scale(
                domain=[domain_start.isoformat(), domain_end.isoformat()]
            ),
        )
        tooltip = [
            alt.Tooltip("note_date:T", title="Дата", format="%Y-%m-%d"),
            alt.Tooltip("period:N", title="Период"),
            alt.Tooltip("body:N", title="Текст"),
        ]
        if multi:
            color = alt.Color(
                "period:N",
                title="Период",
                scale=alt.Scale(range=["#d62728", "#ff7f0e"]),
            )
            rules = (
                alt.Chart(chart_df)
                .mark_rule(strokeDash=[4, 3], strokeWidth=1.5, opacity=0.75)
                .encode(x=x_enc, color=color, tooltip=tooltip)
            )
            points = (
                alt.Chart(chart_df)
                .mark_point(shape="diamond", size=90, filled=True)
                .encode(
                    x=x_enc,
                    y=alt.Y("period:N", title=None),
                    color=color,
                    tooltip=tooltip,
                )
            )
        else:
            rules = (
                alt.Chart(chart_df)
                .mark_rule(
                    color="#d62728",
                    strokeDash=[4, 3],
                    strokeWidth=1.5,
                    opacity=0.75,
                )
                .encode(x=x_enc, tooltip=tooltip)
            )
            points = (
                alt.Chart(chart_df)
                .mark_point(
                    shape="diamond",
                    size=90,
                    filled=True,
                    color="#d62728",
                )
                .encode(
                    x=x_enc,
                    y=alt.Y("period:N", title=None),
                    tooltip=tooltip,
                )
            )
        chart = alt.layer(rules, points).properties(
            height=max(70, 36 * int(chart_df["period"].nunique()) + 40)
        )
        st.altair_chart(chart, use_container_width=True)
