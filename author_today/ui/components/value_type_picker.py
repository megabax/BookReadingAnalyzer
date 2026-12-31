"""Селектор метрики hit / time / avgTime для отчётов."""

from __future__ import annotations

import streamlit as st

from author_today.domain.value_types import (
    DEFAULT_VALUE_TYPE,
    VALUE_TYPE_LABELS,
    VALUE_TYPE_ORDER,
    metric_report_caption,
)


def pick_value_type(*, key: str, help_text: str | None = None) -> str:
    """Вернуть выбранный value_type; default hit."""
    value_type = st.selectbox(
        "Метрика",
        options=list(VALUE_TYPE_ORDER),
        index=VALUE_TYPE_ORDER.index(DEFAULT_VALUE_TYPE),
        format_func=lambda v: VALUE_TYPE_LABELS.get(v, v),
        key=key,
        help=help_text
        or (
            "hit и time суммируются по дням; avgTime усредняется. "
            "Нужны загруженные fetch_runs выбранной метрики."
        ),
    )
    st.caption(metric_report_caption(value_type))
    return value_type
