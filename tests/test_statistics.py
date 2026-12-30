"""Tests for the daily statistics import and the sensor state classes."""

from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.components.sensor import SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.aps_usage.api import APSUsageData
from custom_components.aps_usage.sensor import (
    APSBalanceSensor,
    APSLastPaymentSensor,
    APSOffPeakYesterdaySensor,
    APSOnPeakYesterdaySensor,
    APSThirtyDayKwhSensor,
    APSYesterdayKwhSensor,
)
from custom_components.aps_usage.statistics import (
    SERIES,
    async_import_statistics,
    build_daily_rows,
    statistic_id,
)

TODAY = date(2026, 12, 30)
TOTAL = SERIES["energy_consumption"][1]


def _day(offset: int, **vals) -> dict:
    return {"date": (TODAY - timedelta(days=offset)).isoformat(), **vals}


# ── build_daily_rows ──────────────────────────────────────────────────────────


def test_first_import_skips_today_and_accumulates():
    series = [
        _day(3, totalUsage="10"),
        _day(2, totalUsage="20.5"),
        _day(1, totalUsage="0"),
        _day(0, totalUsage=""),
    ]
    rows = build_daily_rows(series, TOTAL, TODAY, None, 0.0)
    assert rows == [
        (TODAY - timedelta(days=3), 10.0, 10.0),
        (TODAY - timedelta(days=2), 20.5, 30.5),
        (TODAY - timedelta(days=1), 0.0, 30.5),  # a real 0 stays 0
    ]


def test_continues_from_last_imported_day():
    series = [
        _day(3, totalUsage="10"),
        _day(2, totalUsage="20"),
        _day(1, totalUsage="5"),
    ]
    rows = build_daily_rows(series, TOTAL, TODAY, TODAY - timedelta(days=2), 100.0)
    assert rows == [(TODAY - timedelta(days=1), 5.0, 105.0)]


def test_recent_gap_stops_so_the_day_is_retried():
    series = [_day(3, totalUsage="10"), _day(2), _day(1, totalUsage="5")]
    rows = build_daily_rows(series, TOTAL, TODAY, None, 0.0)
    assert rows == [(TODAY - timedelta(days=3), 10.0, 10.0)]


def test_old_gap_is_skipped():
    series = [_day(10, totalUsage="1"), _day(9), _day(8, totalUsage="2")]
    rows = build_daily_rows(series, TOTAL, TODAY, None, 0.0)
    assert [r[0] for r in rows] == [
        TODAY - timedelta(days=10),
        TODAY - timedelta(days=8),
    ]
    assert rows[-1][2] == 3.0


def test_alias_key_and_bad_dates():
    series = [{"date": "garbage", "totalUsage": 9}, _day(1, totalDailyUsage=7)]
    assert build_daily_rows(series, TOTAL, TODAY, None, 0.0) == [
        (TODAY - timedelta(days=1), 7.0, 7.0)
    ]


def test_statistic_id_is_valid():
    assert statistic_id("0539-389128", "energy_consumption") == (
        "aps_usage:0539_389128_energy_consumption"
    )


# ── Sensor state classes (no MEASUREMENT on energy/monetary) ──────────────────


def test_state_classes():
    coord, entry = MagicMock(), MagicMock(entry_id="e")
    for cls in (
        APSYesterdayKwhSensor,
        APSOnPeakYesterdaySensor,
        APSOffPeakYesterdaySensor,
        APSBalanceSensor,
        APSLastPaymentSensor,
    ):
        assert cls(coord, entry).state_class == SensorStateClass.TOTAL
    assert APSThirtyDayKwhSensor(coord, entry).state_class is None


def test_daily_sensor_last_reset_is_that_days_midnight():
    coord, entry = MagicMock(), MagicMock(entry_id="e")
    coord.data = {
        "usage": APSUsageData(
            [_day(2, totalUsage="3"), _day(1, totalUsage="4"), _day(0)],
            [],
            "1",
            "sa",
            "sp",
            "p",
            "a",
        )
    }
    sensor = APSYesterdayKwhSensor(coord, entry)
    assert sensor.native_value == 4.0
    assert sensor.last_reset == dt_util.start_of_local_day(TODAY - timedelta(days=1))


def test_latest_complete_skips_today():
    usage = APSUsageData(
        [_day(2, onPeakUsage="3"), _day(1, onPeakUsage="4"), _day(0, onPeakUsage="9")],
        [],
        "1",
        "sa",
        "sp",
        "p",
        "a",
    )
    assert usage.latest_complete("onPeakUsage") == (
        (TODAY - timedelta(days=1)).isoformat(),
        4.0,
    )
    assert usage.on_peak_kwh_yesterday == 4.0


# ── Recorder round trip ───────────────────────────────────────────────────────


@pytest.fixture
def freeze_today(monkeypatch):
    real_now = dt_util.now

    def fake_now(time_zone=None):
        return real_now(time_zone).replace(
            year=TODAY.year, month=TODAY.month, day=TODAY.day
        )

    monkeypatch.setattr(dt_util, "now", fake_now)


async def test_import_writes_and_resumes(hass: HomeAssistant, freeze_today):
    usage = APSUsageData(
        [
            _day(2, totalUsage="10", onPeakUsage="2", offPeakUsage="8"),
            _day(1, totalUsage="20", onPeakUsage="5", offPeakUsage="15"),
            _day(0, totalUsage=""),
        ],
        [],
        "0539389128",
        "sa",
        "sp",
        "p",
        "addr",
    )
    await async_import_statistics(hass, usage)
    await async_wait_recording_done(hass)

    sid = statistic_id("0539389128", "energy_consumption")
    last = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1, sid, True, {"sum", "state"}
    )
    assert last[sid][0]["sum"] == 30.0
    assert dt_util.as_local(
        dt_util.utc_from_timestamp(last[sid][0]["start"])
    ).date() == (TODAY - timedelta(days=1))

    # Next day APS adds one more day: only that day is appended
    usage.series.insert(-1, _day(0, totalUsage="7"))
    usage.series[-1] = {"date": (TODAY + timedelta(days=1)).isoformat()}
    real_now = dt_util.now
    dt_util.now = lambda tz=None: (
        real_now(tz) + timedelta(days=1)
    )  # restored by fixture teardown
    await async_import_statistics(hass, usage)
    await async_wait_recording_done(hass)

    start = dt_util.as_utc(dt_util.start_of_local_day(TODAY - timedelta(days=5)))
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        None,
        {sid},
        "hour",
        None,
        {"sum", "state"},
    )
    assert [(s["state"], s["sum"]) for s in stats[sid]] == [
        (10.0, 10.0),
        (20.0, 30.0),
        (7.0, 37.0),
    ]


def test_blank_peak_bucket_is_zero_on_posted_days():
    on = SERIES["energy_consumption_on_peak"][1]
    series = [
        _day(2, totalUsage="50", onPeakUsage=""),
        _day(1, totalUsage="60", onPeakUsage="4"),
        _day(0, totalUsage=""),
    ]
    assert build_daily_rows(series, on, TODAY, None, 0.0) == [
        (TODAY - timedelta(days=2), 0.0, 0.0),
        (TODAY - timedelta(days=1), 4.0, 4.0),
    ]
    # day not posted yet (no total): still treated as missing -> retried later
    assert build_daily_rows([_day(1, onPeakUsage="")], on, TODAY, None, 0.0) == []


def test_buckets_add_up_to_total():
    item = {
        "date": "2026-12-29",
        "totalUsage": "117.46",
        "onPeakUsage": "10.73",
        "offPeakUsage": "90.94",
        "superOffPeakUsage": "15.79",
    }
    parts = sum(SERIES[k][1](item) for k in SERIES if k != "energy_consumption")
    assert round(parts, 2) == SERIES["energy_consumption"][1](item)
