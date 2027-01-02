"""Тесты подсветки заметок на воронке / сравнении."""

from __future__ import annotations

from datetime import date

from author_today.storage.mssql_repo import BookNote
from author_today.ui.presenters.notes_highlight import (
    notes_in_period,
    notes_timeline_frame,
)


def test_notes_in_period_inclusive_bounds():
    notes = [
        BookNote(1, 10, date(2026, 6, 30), "до"),
        BookNote(2, 10, date(2026, 7, 1), "начало"),
        BookNote(3, 10, date(2026, 7, 15), "середина"),
        BookNote(4, 10, date(2026, 7, 31), "конец"),
        BookNote(5, 10, date(2026, 8, 1), "после"),
    ]
    got = notes_in_period(notes, date(2026, 7, 1), date(2026, 7, 31))
    assert [n.note_id for n in got] == [2, 3, 4]


def test_notes_timeline_frame_sorted_and_labeled():
    notes = [
        BookNote(2, 1, date(2026, 7, 10), "вторая"),
        BookNote(1, 1, date(2026, 7, 5), "первая"),
    ]
    df = notes_timeline_frame(notes, period_label="A")
    assert list(df["note_date"]) == [date(2026, 7, 5), date(2026, 7, 10)]
    assert list(df["period"]) == ["A", "A"]
    assert "первая" in df.iloc[0]["label"]


def test_notes_timeline_frame_empty():
    df = notes_timeline_frame([])
    assert df.empty
    assert list(df.columns) == ["note_date", "body", "period", "label"]
