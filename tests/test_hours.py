from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from youbike_patterns.config import Config
from youbike_patterns.organize.hours import build_hours, rain_intensity_label


def _weather(precipitation: list[float]) -> pd.DataFrame:
    hours = pd.date_range("2023-06-30 20:00", periods=len(precipitation), freq="h")
    return pd.DataFrame(
        {
            "hour_start": hours.astype("datetime64[us]"),
            "precipitation_mm": np.array(precipitation, dtype="float32"),
            "is_trace": False,
            "is_missing": False,
        }
    )


def _calendar() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": [date(2023, 6, 30), date(2023, 7, 1)],
            "is_day_off": [False, True],
            "note_zh": ["", ""],
        }
    )


def test_rainy_and_dry_flags_respect_the_buffer(config: Config) -> None:
    # 20:00 rain, then dry; with a 2-hour buffer the first truly dry hour is 23:00.
    hours = build_hours(_weather([3.0, 0.0, 0.0, 0.0, 0.0]), _calendar(), config)
    assert hours["is_rainy"].tolist() == [True, False, False, False, False]
    assert hours["is_dry"].tolist() == [False, False, False, True, True]


def test_calendar_and_split_labels(config: Config) -> None:
    hours = build_hours(_weather([0.0] * 6), _calendar(), config)
    assert hours["day_type"].tolist() == ["workday"] * 4 + ["day_off"] * 2
    assert hours["split"].tolist() == ["learn"] * 4 + ["validate"] * 2


def test_typhoon_and_work_suspension_flags(config: Config) -> None:
    hours = build_hours(
        _weather([0.0] * 6),
        _calendar(),
        config,
        typhoon_days={date(2023, 7, 1)},
        work_suspension_days={date(2023, 6, 30)},
    )
    assert hours["is_typhoon_day"].tolist() == [False] * 4 + [True] * 2
    assert hours["is_work_suspension_day"].tolist() == [True] * 4 + [False] * 2
    # Without lists, no day is flagged.
    plain = build_hours(_weather([0.0] * 6), _calendar(), config)
    assert not plain["is_typhoon_day"].any()
    assert not plain["is_work_suspension_day"].any()


def test_rain_intensity_bins() -> None:
    labels = rain_intensity_label(pd.Series([0.0, 0.5, 1.9, 2.0, 7.0, 25.0]), (0.5, 2.0, 5.0, 10.0))
    assert labels.tolist() == ["", "0.5-2 mm", "0.5-2 mm", "2-5 mm", "5-10 mm", ">=10 mm"]
