"""Check today's PV yield from the Energy dashboard's short-term statistics."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from custom_components.open_hems.solar_yield import (
    SolarYield,
    daily_solar_yield,
    statistics_during_period,
)


def stat(start, total):
    return {"start": start.timestamp(), "sum": total}


class SolarYieldTest(unittest.IsolatedAsyncioTestCase):
    async def test_queries_short_term_from_local_midnight(self):
        midnight = datetime(2026, 12, 13, 23, tzinfo=UTC)
        baseline = midnight - timedelta(minutes=5)
        now = midnight + timedelta(minutes=12)
        latest = midnight + timedelta(minutes=5)
        ids = {"sensor.mppt_1_energy", "sensor.mppt_2_energy"}
        rows = dict(
            zip(
                sorted(ids),
                (
                    [stat(baseline, 400), stat(latest, 402)],
                    [stat(baseline, 910), stat(latest, 911.5)],
                ),
                strict=True,
            )
        )
        hass = SimpleNamespace(
            config=SimpleNamespace(components={"energy", "recorder"})
        )
        manager = SimpleNamespace(
            data={
                "energy_sources": [
                    *(
                        {"type": "solar", "stat_energy_from": entity}
                        for entity in sorted(ids)
                    ),
                    {"type": "grid", "stat_energy_from": "sensor.grid_energy"},
                ]
            }
        )
        recorder = SimpleNamespace(async_add_executor_job=AsyncMock(return_value=rows))
        with (
            patch(
                "custom_components.open_hems.solar_yield.async_get_manager",
                return_value=manager,
            ),
            patch(
                "custom_components.open_hems.solar_yield.get_instance",
                return_value=recorder,
            ),
            patch("homeassistant.util.dt.DEFAULT_TIME_ZONE", ZoneInfo("Europe/Zurich")),
        ):
            solar_yield = SolarYield(hass)
            self.assertEqual(await solar_yield.update(now), 3.5)
            self.assertEqual(await solar_yield.update(now + timedelta(seconds=5)), 3.5)
        recorder.async_add_executor_job.assert_awaited_once_with(
            statistics_during_period,
            hass,
            baseline,
            now,
            ids,
            "5minute",
            {"energy": "kWh"},
            {"sum"},
        )

    def test_does_not_report_partial_totals_and_preserves_zero(self):
        midnight = datetime(2026, 12, 14, tzinfo=UTC)
        baseline = midnight - timedelta(minutes=5)
        now = midnight + timedelta(minutes=10)
        ids = {"pv1", "pv2"}
        rows = {
            "pv1": [
                stat(baseline, 40),
                stat(midnight, 40),
                stat(midnight + timedelta(minutes=5), 43),
            ],
            "pv2": [stat(baseline, 90), stat(midnight, 90)],
        }
        self.assertEqual(daily_solar_yield(rows, ids, midnight, now), 0)
        self.assertIsNone(
            daily_solar_yield(rows, ids, midnight, now + timedelta(hours=1))
        )
        rows["pv2"].pop(0)
        self.assertIsNone(daily_solar_yield(rows, ids, midnight, now))
