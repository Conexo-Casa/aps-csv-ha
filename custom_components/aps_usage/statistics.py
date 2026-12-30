"""Import APS daily usage into Home Assistant long-term statistics.

APS publishes usage one day late, as one total per day. A sensor can't carry
that correctly — it would credit yesterday's usage to today. Instead, each day
is written as an external statistic dated at that day's local midnight (the same
approach the core Opower integration uses), so the Energy dashboard shows every
day's grid consumption on the right date.

Statistic ids (add them under Settings → Dashboards → Energy → Grid consumption):
    aps_usage:<account>_energy_consumption           total kWh per day
    aps_usage:<account>_energy_consumption_on_peak   on-peak kWh per day
    aps_usage:<account>_energy_consumption_off_peak  off-peak kWh per day
    aps_usage:<account>_energy_consumption_super_off_peak  super off-peak kWh per day
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from .api import APSUsageData
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# ── A gap this recent is assumed to be "APS hasn't posted it yet" ─────────────
# Import stops at such a gap so the day can still be added on a later poll.
# Older gaps are treated as permanent and skipped.
RECENT_GAP_DAYS = 3


# ── Field readers ─────────────────────────────────────────────────────────────


def _number(item: dict[str, Any], *keys: str) -> float | None:
    """Return the first key that holds a real number (0 included), else None.

    A missing value must stay None: counting "not reported" as 0 kWh would
    write a confident, wrong day into long-term statistics.
    """
    for key in keys:
        val = item.get(key)
        if val is None or val == "":
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _total(item: dict[str, Any]) -> float | None:
    return _number(item, "totalUsage", "totalDailyUsage")


def _bucket(key: str) -> Callable[[dict[str, Any]], float | None]:
    """Time-of-use bucket: blank means 0 kWh once APS has posted the day's total.

    APS leaves on-peak blank on weekends and holidays (no on-peak hours), so a
    blank bucket on a posted day is a real zero, not missing data.
    """

    def read(item: dict[str, Any]) -> float | None:
        val = _number(item, key)
        if val is None and _total(item) is not None:
            return 0.0
        return val

    return read


SERIES: dict[str, tuple[str, Callable[[dict[str, Any]], float | None]]] = {
    "energy_consumption": ("consumption", _total),
    "energy_consumption_on_peak": ("on-peak consumption", _bucket("onPeakUsage")),
    "energy_consumption_off_peak": ("off-peak consumption", _bucket("offPeakUsage")),
    "energy_consumption_super_off_peak": (
        "super off-peak consumption",
        _bucket("superOffPeakUsage"),
    ),
}


def statistic_id(account_id: str, suffix: str) -> str:
    """Build a valid external statistic id for this account."""
    acct = re.sub(r"[^a-z0-9_]", "_", (account_id or "account").lower())
    return f"{DOMAIN}:{acct}_{suffix}"


# ── Pure row builder (unit-tested) ────────────────────────────────────────────


def build_daily_rows(
    series: list[dict[str, Any]],
    value_fn: Callable[[dict[str, Any]], float | None],
    today: date,
    last_day: date | None,
    last_sum: float,
) -> list[tuple[date, float, float]]:
    """Return (day, state, running_sum) for days not yet imported.

    - Only complete days (before ``today``) are imported.
    - Days on or before ``last_day`` are already in the database.
    - A missing value within RECENT_GAP_DAYS of today stops the import there,
      so that day and the ones after it are retried on the next poll.
    """
    by_day: dict[date, dict[str, Any]] = {}
    for item in series:
        try:
            day = datetime.strptime(item["date"], "%Y-%m-%d").date()
        except (KeyError, TypeError, ValueError):
            continue
        by_day[day] = item

    rows: list[tuple[date, float, float]] = []
    total = last_sum
    for day in sorted(by_day):
        if day >= today or (last_day is not None and day <= last_day):
            continue
        value = value_fn(by_day[day])
        if value is None:
            if (today - day).days <= RECENT_GAP_DAYS:
                break
            continue
        total = round(total + value, 3)
        rows.append((day, value, total))
    return rows


# ── Recorder glue ─────────────────────────────────────────────────────────────


async def async_import_statistics(hass: HomeAssistant, usage: APSUsageData) -> None:
    """Add any new complete days from ``usage`` to the external statistics."""
    today = dt_util.now().date()
    for suffix, (label, value_fn) in SERIES.items():
        stat_id = statistic_id(usage.account_id, suffix)
        last = await get_instance(hass).async_add_executor_job(
            get_last_statistics, hass, 1, stat_id, True, {"sum"}
        )
        last_day: date | None = None
        last_sum = 0.0
        if last.get(stat_id):
            row = last[stat_id][0]
            last_day = dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date()
            last_sum = float(row.get("sum") or 0.0)

        rows = build_daily_rows(usage.series, value_fn, today, last_day, last_sum)
        if not rows:
            continue

        metadata = StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=f"APS {label}",
            source=DOMAIN,
            statistic_id=stat_id,
            unit_class=EnergyConverter.UNIT_CLASS,
            unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
        stats = [
            StatisticData(
                start=dt_util.as_utc(dt_util.start_of_local_day(day)),
                state=state,
                sum=total,
            )
            for day, state, total in rows
        ]
        async_add_external_statistics(hass, metadata, stats)
        _LOGGER.debug(
            "APS: imported %d day(s) into %s (%s → %s)",
            len(stats),
            stat_id,
            rows[0][0],
            rows[-1][0],
        )
