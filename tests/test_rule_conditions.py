"""Check rule expressions saved by the editor against the runtime evaluator."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import voluptuous as vol

from custom_components.open_hems.workspace import (
    condition_readings,
    evaluate_conditions,
    matches_conditions,
    validate_workspace,
)


class RuleConditionsTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 12, 1, tzinfo=UTC)
        self.states = {}
        self.hass = SimpleNamespace(states=self.states)
        self.registry = {}
        registry = patch(
            "custom_components.open_hems.workspace.er.async_get",
            return_value=SimpleNamespace(async_get=self.registry.get),
        )
        registry.start()
        self.addCleanup(registry.stop)

    def report(self, entity, state, **attributes):
        self.states[entity] = SimpleNamespace(
            state=state, attributes=attributes, last_reported=self.now
        )

    def rule(self, conditions, **fields):
        rule = {
            "id": "heat",
            "name": "Warmwasser",
            "start": [{"entity": "switch.hot_water", "service": "turn_on"}],
            "conditions": conditions,
            "enabled": True,
            **fields,
        }
        return validate_workspace({"device_rules": [rule]}, {})["device_rules"][0]

    def matches(self, rule, *, local=None):
        return matches_conditions(
            self.hass, {}, rule, self.now, local or self.now, None, False
        )

    def test_logic_and_groups_use_three_valued_conditions(self):
        first = {
            "source": "entity",
            "entity": "person.timo",
            "op": "eq",
            "value": "home",
        }
        second = {
            "source": "entity",
            "entity": "climate.living",
            "attribute": "hvac_action",
            "op": "eq",
            "value": "heating",
        }
        self.report("person.timo", "home")
        self.report("climate.living", "heat", hvac_action="idle")
        for logic, expected in {
            "all": False,
            "any": True,
            "nand": True,
            "nor": False,
            "xor": True,
            "xnor": False,
        }.items():
            with self.subTest(logic=logic):
                self.assertEqual(
                    self.matches(self.rule([first, second], logic=logic)), expected
                )
        third = {"source": "time", "op": "ge", "value": "00:00"}
        self.report("climate.living", "heat", hvac_action="heating")
        self.assertTrue(self.matches(self.rule([first, second, third], logic="xor")))
        self.assertFalse(self.matches(self.rule([first, second, third], logic="one")))
        self.report("climate.living", "heat", hvac_action="idle")
        group = {"source": "group", "logic": "nor", "conditions": [second]}
        self.assertTrue(self.matches(self.rule([first, group])))
        self.states.pop("climate.living")
        self.assertFalse(self.matches(self.rule([first, group])))
        self.assertFalse(self.matches(self.rule([first, second], logic="xor")))
        self.assertTrue(self.matches(self.rule([first, second], logic="any")))
        self.assertTrue(self.matches(self.rule([], logic="xor")))

    def test_multiple_entities_normalize_and_report_invalid_inputs(self):
        self.report("sensor.mppt_no", "1.2", unit_of_measurement="kW")
        self.report("sensor.mppt_sw", "800", unit_of_measurement="W")
        condition = {
            "source": "calculation",
            "calculation": "sum",
            "operands": [{"entity": "sensor.mppt_no"}, {"entity": "sensor.mppt_sw"}],
            "op": "eq",
            "value": 2000,
        }
        rule = self.rule([condition])
        self.assertEqual(
            tuple(row["entity"] for row in condition_readings(rule["conditions"][0])),
            ("sensor.mppt_no", "sensor.mppt_sw"),
        )
        self.assertTrue(self.matches(rule))
        self.assertTrue(
            self.matches(
                self.rule([{**condition, "calculation": "difference", "value": 400}])
            )
        )
        self.assertTrue(
            self.matches(
                self.rule([{**condition, "calculation": "quotient", "value": 1.5}])
            )
        )
        self.report("sensor.mppt_sw", "800", unit_of_measurement="Wh")
        self.assertFalse(self.matches(rule))
        self.assertFalse(self.matches(self.rule([condition], logic="nor")))
        self.report("sensor.mppt_sw", "0", unit_of_measurement="W")
        self.assertFalse(
            self.matches(
                self.rule([{**condition, "calculation": "quotient", "op": "ne"}])
            )
        )
        self.now += timedelta(minutes=3)
        self.assertFalse(self.matches(self.rule([condition], logic="nand")))
        with self.assertRaises(vol.Invalid):
            self.rule([{**condition, "operands": condition["operands"][:1]}])

    def test_forecast_sum_has_a_longer_default_age_and_reports_stale_operands(self):
        no, sw = "sensor.forecast_no", "sensor.forecast_sw"
        for entity, value in ((no, "2.92"), (sw, "2.101")):
            self.report(entity, value, unit_of_measurement="kWh")
            self.registry[entity] = SimpleNamespace(platform="forecast_solar")
        self.now += timedelta(minutes=35)
        condition = {
            "source": "calculation",
            "calculation": "sum",
            "operands": [{"entity": no}, {"entity": sw}],
            "op": "ge",
            "value": 3,
        }
        self.assertTrue(self.matches(self.rule([condition])))
        self.registry.pop(sw)
        issues = []
        self.assertIsNone(
            evaluate_conditions(
                self.hass,
                {},
                self.rule([condition]),
                self.now,
                self.now,
                None,
                False,
                issues,
            )
        )
        self.assertEqual(issues, [{"entity": sw, "reason": "rule_input_stale"}])
        operands = [{"entity": no}, {"entity": sw, "max_age": 3600}]
        self.assertTrue(self.matches(self.rule([{**condition, "operands": operands}])))
        self.now += timedelta(hours=2)
        self.assertFalse(self.matches(self.rule([condition], logic="nor")))

    def test_weekday_uses_local_date_and_overnight_ranges_exclude_end(self):
        overnight = {
            "source": "time_range",
            "op": "eq",
            "value": "22:00",
            "end_time": "06:00",
        }
        saturday = {"source": "weekday", "op": "eq", "value": [5]}
        rule = self.rule([overnight, saturday])
        self.assertTrue(self.matches(rule))
        self.assertTrue(self.matches(rule, local=self.now.replace(hour=22)))
        self.assertFalse(self.matches(rule, local=self.now.replace(hour=6)))
        self.assertFalse(self.matches(rule, local=self.now - timedelta(days=1)))
