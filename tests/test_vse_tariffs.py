"""Exercise VSE product selection, calendar boundaries and offline operation."""

import json
import unittest
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientConnectionError

from custom_components.open_hems.load_management import PriceSlot, price_slots
from custom_components.open_hems.vse_source import (
    VseSource,
    interval_prices,
    public_https,
)
from custom_components.open_hems.vse_tariffs import (
    ZONE,
    Book,
    Catalog,
    TariffError,
    day_start,
)
from custom_components.open_hems.workspace import evaluate_conditions

TBW = Path(__file__).parent / "fixtures" / "tbw_wilstrom_basis.json"
MINUTE = timedelta(minutes=1)


def tbw_document():
    return json.loads(TBW.read_bytes())


def at(value):
    return datetime.fromisoformat(value).replace(tzinfo=ZONE).astimezone(UTC)


def bands(start, end, price, **fields):
    return {"from": start, "to": end, "price": price, "priceUnit": "CHF/kWh", **fields}


def selection(catalog, *, vat="gross", rate=8.1):
    product = next(
        row for row in catalog.describe()["products"] if row["type"] == "electricity"
    )
    return {
        "name": catalog.name,
        "url": "https://provider.example.org/tariffs.json",
        "operator": catalog.number,
        "product": product["id"],
        "components": product["suggestions"],
        "vat": vat,
        "vat_rate": rate,
    }


def constant_document():
    return {
        "dsoName": "EVU Test",
        "dsoNumber": 12340012345,
        "tariffs": [
            {
                "tariffName": f"Haushalt {kind}",
                "tariffType": kind,
                "customerType": "Haushalt",
                "tariffForm": "constant",
                "startDate": "2026-01-01",
                "endDate": "2026-12-31",
                "prices": {"energy": [bands("00:00", "00:00", price)]},
            }
            for kind, price in (("electricity", 0.20), ("grid", 0.05))
        ],
    }


def read(book, now):
    return book.slots(now, now + MINUTE / 60)[0]


class VseCalendarTest(unittest.TestCase):
    def test_tbw_standard_matches_both_official_price_lists(self):
        catalog = Catalog(tbw_document())
        config = selection(catalog)
        self.assertEqual(
            set(config["components"]),
            {"electricity", "grid", "metering", "regional_fees"},
        )
        book = Book(catalog.selected(config), config)
        self.assertTrue(book.complete)
        for value, expected in (
            ("2026-02-02T07:00", 0.3518),
            ("2026-02-02T21:00", 0.3085),
            ("2026-08-03T07:00", 0.3085),
            ("2026-08-03T21:00", 0.2328),
            ("2027-02-01T07:00", 0.3313),
            ("2027-02-01T21:00", 0.288),
            ("2027-08-02T07:00", 0.2795),
            ("2027-08-02T21:00", 0.2037),
            # TBW publishes overlapping windows with equal rates on these
            # weekend mornings. They are one payable unit rate.
            ("2027-08-01T04:00", 0.2037),
            ("2027-08-01T23:59", 0.2037),
        ):
            with self.subTest(value=value):
                self.assertEqual(read(book, at(value)).price, expected)
        self.assertAlmostEqual(
            sum(row["price"] for row in book.separate_charges(at("2027-09-01T09:00"))),
            12.98,
        )

    def test_tariff_level_uses_each_season_and_the_full_week(self):
        catalog = Catalog(tbw_document())
        config = selection(catalog)
        book = Book(catalog.selected(config), config)
        same_price = 0.3085  # Winter low and summer high in 2026.
        self.assertEqual(book.tariff_level(at("2026-02-02T21:00"), same_price), "low")
        self.assertEqual(book.tariff_level(at("2026-04-01T07:00"), same_price), "high")
        for stamp, expected in (
            ("2026-02-07T11:00", "low"),
            ("2027-08-02T06:59", "low"),
            ("2027-08-02T07:00", "high"),
            ("2027-08-02T21:00", "low"),
            ("2027-10-04T07:00", "high"),
        ):
            now = at(stamp)
            self.assertEqual(book.tariff_level(now, read(book, now).price), expected)
        self.assertIsNone(book.tariff_level(at("2028-01-01T00:00"), same_price))

    def test_rules_compare_tariff_level_and_keep_unknown_indeterminate(self):
        now = at("2026-02-02T21:00")
        condition = {"source": "tariff_level", "op": "eq", "value": "low"}
        rule = {"conditions": [{"source": "group", "logic": "all", "conditions": [condition]}]}
        for level, expected in ((None, None), ("low", True), ("high", False)):
            self.assertIs(evaluate_conditions(
                Mock(), {"current_tariff_level": level}, rule, now, now.astimezone(ZONE), 0.3, False
            ), expected)
        condition["op"] = "ne"
        self.assertIsNone(evaluate_conditions(
            Mock(), {}, rule, now, now.astimezone(ZONE), 0.3, False
        ))

    def test_year_and_season_rollover_without_refresh(self):
        catalog = Catalog(tbw_document())
        config = selection(catalog)
        book = Book(catalog.selected(config), config)
        for boundary, earlier, later in (
            ("2027-01-01T00:00", 0.3085, 0.288),
            ("2027-04-01T00:00", 0.288, 0.2037),
            ("2027-10-01T00:00", 0.2037, 0.288),
        ):
            now = at(boundary)
            self.assertEqual(read(book, now - MINUTE).price, earlier)
            self.assertEqual(read(book, now).price, later)
        self.assertEqual(
            book.coverage(date(2027, 7, 1)), (date(2026, 1, 1), date(2027, 12, 31))
        )
        self.assertEqual(book.slots(at("2028-01-01T00:00"), at("2028-01-01T00:01")), ())

    def test_net_rates_grossed_once_and_absence_is_not_zero(self):
        catalog = Catalog(constant_document())
        config = selection(catalog, vat="net")
        partial = Book(catalog.selected(config), config)
        now = at("2026-01-01T00:00")
        self.assertFalse(partial.complete)
        self.assertEqual(read(partial, now).price, 0.27025)
        config["fees_confirmed"] = True
        book = Book(catalog.selected(config), config)
        self.assertTrue(book.complete)
        self.assertEqual(read(book, now).price, 0.27025)
        self.assertIsNone(book.tariff_level(now, 0.27025))
        self.assertEqual(
            book.next_change(read(book, now)), (at("2027-01-01T00:00"), None)
        )

    def test_clock_changes_preserve_elapsed_time_and_both_folds(self):
        document = constant_document()
        document["tariffs"][0]["prices"]["energy"] = [
            bands("00:00", "02:30", 0.20),
            bands("02:30", "23:59", 0.30),
        ]
        catalog = Catalog(document)
        config = selection(catalog)
        book = Book(catalog.selected(config), config)
        for day, hours in ((date(2026, 3, 29), 23), (date(2026, 10, 25), 25)):
            start, end = day_start(day), day_start(day + timedelta(days=1))
            result = book.slots(start, end)
            self.assertEqual(
                sum((slot.end - slot.start for slot in result), timedelta()),
                timedelta(hours=hours),
            )
        for fold in (0, 1):
            for minute, expected in ((15, 0.25), (45, 0.35)):
                now = datetime(
                    2026, 10, 25, 2, minute, tzinfo=ZONE, fold=fold
                ).astimezone(UTC)
                self.assertEqual(read(book, now).price, expected)
        self.assertEqual(read(book, at("2026-03-29T03:00")).price, 0.35)

    def test_gaps_conflicting_and_invalid_prices_fail_validation(self):
        for rates, explanation in (
            ([bands("00:00", "07:00", 0.20)], "Lücke"),
            (
                [bands("00:00", "00:00", 0.20), bands("00:00", "07:00", 0.30)],
                "Widersprüchliche",
            ),
            ([bands("00:00", "00:00", None)], "numerischer Preis"),
            ([bands("00:00", "00:00", True)], "numerischer Preis"),
            ([bands("00:00", "00:00", 0.2, weekdays=["Mo"])], "Preistag fehlt"),
        ):
            doc = constant_document()
            doc["tariffs"][0]["prices"]["energy"] = rates
            catalog = Catalog(doc)
            config = selection(catalog)
            with (
                self.subTest(rates=rates),
                self.assertRaisesRegex(TariffError, explanation),
            ):
                Book(catalog.selected(config), config)

    def test_dynamic_source_uses_grid_component_and_allows_explicit_negative_price(
        self,
    ):
        doc = constant_document()
        url = "https://provider.example.org/dynamic.json"
        doc["tariffs"][1]["tariffForm"] = "dynamic"
        doc["tariffs"][1]["prices"] = {"dynamic": {"url": url}}
        payload = {
            "prices": [
                {
                    "start_timestamp": "2026-01-01T00:00:00+01:00",
                    "end_timestamp": "2026-01-01T00:15:00+01:00",
                    "grid": [{"unit": "CHF_kWh", "value": -0.01}],
                    "integrated": [{"unit": "CHF_kWh", "value": 0.47}],
                }
            ]
        }
        now = at("2026-01-01T00:00")
        catalog = Catalog(doc)
        config = selection(catalog)
        result = interval_prices(payload, "grid")
        book = Book(catalog.selected(config), config, {f"grid {url}": result})
        self.assertEqual(read(book, now).price, 0.19)
        self.assertEqual(book.slots(now + 15 * MINUTE, now + 16 * MINUTE), ())
        self.assertEqual(interval_prices(payload, "electricity"), ())
        self.assertEqual(
            price_slots(
                [
                    {
                        "start": now.isoformat(),
                        "end": (now + MINUTE).isoformat(),
                        "price": False,
                    }
                ]
            ),
            (),
        )

    def test_equal_dynamic_prices_do_not_bridge_missing_slots(self):
        doc = constant_document()
        url = "https://provider.example.org/dynamic.json"
        doc["tariffs"][1].update(tariffForm="dynamic", prices={"dynamic": {"url": url}})
        catalog = Catalog(doc)
        config = selection(catalog)
        start = at("2026-12-25T23:00")
        slots = tuple(
            PriceSlot(start + a * MINUTE, start + b * MINUTE, 0.1)
            for a, b in ((0, 60), (60, 90), (120, 180))
        )
        book = Book(catalog.selected(config), config, {f"grid {url}": slots})
        current = read(book, start + 70 * MINUTE)
        self.assertEqual(book.period_start(current), start)
        self.assertEqual(book.next_change(current), (start + 90 * MINUTE, None))
        after = read(book, start + 130 * MINUTE)
        self.assertEqual(book.period_start(after), start + 120 * MINUTE)

    def test_unknown_window_does_not_turn_an_off_comparison_into_a_permission(self):
        now = at("2026-01-01T00:00")
        for logic in ("all", "nand", "nor"):
            self.assertIsNone(
                evaluate_conditions(
                    Mock(),
                    {},
                    {
                        "conditions": [
                            {"source": "window", "op": "eq", "value": "off"}
                        ],
                        "logic": logic,
                    },
                    now,
                    now.astimezone(ZONE),
                    None,
                    None,
                )
            )

    def test_source_addresses_are_limited_to_public_https(self):
        self.assertTrue(public_https("https://www.tb-wil.ch/tarife/quelle.json"))
        for url in (
            "http://provider.example.org",
            "https://localhost",
            "https://192.168.1.2",
            "https://[::1]",
            "https://legit.example.org@localhost",
            "https://provider.example.org:8123",
        ):
            self.assertFalse(public_https(url), url)


class VseCacheTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.catalog = Catalog(tbw_document())
        self.config = selection(self.catalog)
        self.clock = patch(
            "custom_components.open_hems.vse_source.dt_util.utcnow"
        ).start()
        self.clock.return_value = self.now = at("2026-12-14T18:00")
        self.hass = SimpleNamespace(async_add_executor_job=self.executor)
        self.entry = SimpleNamespace(entry_id="test")
        self.store = AsyncMock()
        self.store.async_load.side_effect = lambda: deepcopy(self.saved)
        self.store.async_save.side_effect = self.save
        self.saved = None
        mock_store = patch(
            "custom_components.open_hems.vse_source.vse_store", return_value=self.store
        )
        self.addCleanup(mock_store.stop)
        mock_store.start()
        self.addCleanup(patch.stopall)

    @staticmethod
    async def executor(function, *args):
        return function(*args)

    async def save(self, value):
        self.saved = deepcopy(value)

    def source(self):
        result = VseSource(self.hass, self.entry, self.config)
        result._directory_if_needed = AsyncMock()
        result._changed = AsyncMock()
        result._schedule = Mock()
        return result

    async def test_weekend_is_one_period_including_the_early_monday_hours(self):
        source = self.source()
        with patch(
            "custom_components.open_hems.vse_source.async_catalog",
            return_value=self.catalog,
        ):
            await source.async_refresh(force=True)
        start, end = at("2026-12-25T21:00"), at("2026-12-28T07:00")
        for stamp in ("2026-12-25T22:35", "2026-12-26T00:00", "2026-12-28T06:59"):
            now = at(stamp)
            result = source.status(now)
            self.assertEqual(result["current_from"], start.isoformat())
            self.assertEqual(result["current_until"], end.isoformat())
            self.assertEqual(result["cheapest"], [start.isoformat(), end.isoformat()])
            self.assertEqual(result["next"], end.isoformat())
            self.assertEqual(result["next_level"], "high")
            self.assertEqual(result["next_price"], 0.3518)
            self.assertEqual(result["slots"][0]["end"], end.isoformat())
            self.assertEqual(
                result["slots"][-1]["end"], (now + timedelta(hours=72)).isoformat()
            )
        friday = source.status(at("2026-12-25T22:35"))
        self.assertEqual((friday["min"], friday["max"]), (0.3085, 0.3085))
        self.assertEqual(len(friday["slots"]), 3)
        self.assertEqual(source.status(end)["next_level"], "low")
        self.assertEqual(
            source.status(end)["cheapest"],
            [at("2026-12-28T21:00").isoformat(), at("2026-12-29T07:00").isoformat()],
        )

    async def test_restart_outage_and_expiry_use_last_good_profile(self):
        self.config["fallback"] = 0.42
        source = self.source()
        with patch(
            "custom_components.open_hems.vse_source.async_catalog",
            return_value=self.catalog,
        ):
            await source.async_refresh(force=True)
        self.assertEqual(source.status(self.now)["price"], 0.3518)
        self.assertEqual(source.status(self.now)["next_price"], 0.3085)
        self.assertEqual(source._next_catalog, self.now + timedelta(days=1))
        later = self.now + timedelta(hours=6)
        self.clock.return_value = later
        restarted = self.source()
        await restarted.async_setup()
        with patch(
            "custom_components.open_hems.vse_source.async_catalog",
            side_effect=ClientConnectionError,
        ):
            await restarted.async_refresh(force=True)
        self.assertEqual(restarted.status(later)["state"], "cached")
        self.assertEqual(restarted.status(later)["price"], 0.3085)
        cutoff = at("2028-01-01T00:00")
        self.assertEqual(restarted.status(cutoff)["state"], "fallback")
        self.assertEqual(restarted.planning(cutoff), ())
        self.assertEqual(restarted.accounting(cutoff, cutoff + MINUTE)[0].price, 0.42)
        restarted.config = {
            key: value for key, value in self.config.items() if key != "fallback"
        }
        self.assertIsNone(restarted.fallback())

    async def test_revision_splits_historical_metering_at_activation(self):
        source = self.source()
        with patch(
            "custom_components.open_hems.vse_source.async_catalog",
            return_value=self.catalog,
        ):
            await source.async_refresh(force=True)
        at_change = self.now + MINUTE
        data = tbw_document()
        row = next(
            row
            for row in data["tariffs"]
            if row["tariffName"] == "Wil.Strom Energie 2026"
        )
        row["prices"]["energy"][0]["price"] = 0.2946
        self.clock.return_value = at_change
        with patch(
            "custom_components.open_hems.vse_source.async_catalog",
            return_value=Catalog(data),
        ):
            await source.async_refresh(force=True)
        intervals = source.accounting(self.now, at_change + MINUTE)
        self.assertEqual(
            intervals,
            (
                PriceSlot(self.now, at_change, 0.3518),
                PriceSlot(at_change, at_change + MINUTE, 0.4518),
            ),
        )
        source = self.source()
        await source.async_setup()
        self.assertEqual(source.accounting(self.now, at_change + MINUTE), intervals)
