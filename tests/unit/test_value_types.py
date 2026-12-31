"""Тесты value_type / normalize_value_type."""

from __future__ import annotations

import pytest

from author_today.domain.value_types import (
    metric_column_label,
    normalize_value_type,
    normalize_value_types,
    uses_sum_aggregation,
)
from author_today.errors import ConfigError


def test_normalize_value_type_ok():
    assert normalize_value_type("hit") == "hit"
    assert normalize_value_type("time") == "time"
    assert normalize_value_type("avgTime") == "avgTime"


def test_normalize_value_type_rejects_unknown():
    with pytest.raises(ConfigError, match="Неизвестный value_type"):
        normalize_value_type("clicks")


def test_normalize_value_types_order_and_unique():
    assert normalize_value_types(["avgTime", "hit", "hit", "time"]) == (
        "hit",
        "time",
        "avgTime",
    )


def test_normalize_value_types_empty_raises():
    with pytest.raises(ConfigError, match="хотя бы одну метрику"):
        normalize_value_types([])


def test_metric_column_label_and_aggregation():
    assert metric_column_label("hit") == "Просмотры"
    assert metric_column_label("time") == "Время"
    assert metric_column_label("avgTime") == "Среднее время"
    assert uses_sum_aggregation("hit") is True
    assert uses_sum_aggregation("time") is True
    assert uses_sum_aggregation("avgTime") is False
