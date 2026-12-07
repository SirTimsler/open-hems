"""Regression tests for measurement windows and ratios."""

import unittest

from custom_components.open_hems.efficiency import (
    BatteryPowerMeter,
    BatterySample,
    BatteryWindow,
    HeatingSample,
    HeatingWindow,
    inverter_efficiency,
)


class EfficiencyCalculationsTest(unittest.TestCase):
    def test_inverter_checks_direction_and_minimum_power(self):
        self.assertEqual(inverter_efficiency(3800, 4000, 100), 95)
        self.assertIsNone(inverter_efficiency(20, 50, 100))
        self.assertIsNone(inverter_efficiency(1200, 1100, 100))
        self.assertIsNone(inverter_efficiency(-30, 300, 100))

    def test_signed_power_counts_each_direction_and_does_not_bridge_gaps(self):
        meter = BatteryPowerMeter(15000)
        self.assertEqual(meter.update(0, 50, -3600), BatterySample(0, 50, 0, 0))
        self.assertEqual(meter.update(0, 50, -3600), BatterySample(0, 50, 0, 0))
        sample = meter.update(100, 52, 3600)
        self.assertAlmostEqual(sample.charged, 0.025)
        self.assertAlmostEqual(sample.discharged, 0.025)
        sample = meter.update(200, 50, 3600)
        self.assertAlmostEqual(sample.charged, 0.025)
        self.assertAlmostEqual(sample.discharged, 0.125)
        self.assertIsNone(meter.update(321, 50, 3600))
        self.assertEqual(meter.update(321, 50, 3600), BatterySample(321, 50, 0, 0))
        self.assertIsNone(meter.update(330, 50, 20000))
        self.assertEqual(meter.update(340, 50, 3600), BatterySample(340, 50, 0, 0))

    def test_battery_uses_interpolated_crossings_on_both_legs(self):
        meter = BatteryWindow(15000)
        soc_values = (48, 50, 52, 54, 56, 58, 60, 62, 63, 62, 60, 58, 56, 54, 52)
        for index, soc in enumerate(soc_values):
            charged = 100 + (soc if index <= 8 else 63) * 0.18
            discharged = 80 if index <= 8 else 80 + (63 - soc) * 0.16
            result = meter.update(BatterySample(index * 120, soc, charged, discharged))
            if index < len(soc_values) - 1:
                self.assertIsNone(result)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result.charged_kwh, 1.8)
        self.assertAlmostEqual(result.discharged_kwh, 1.6)
        self.assertEqual((result.lower_soc, result.upper_soc), (53, 63))
        self.assertAlmostEqual(result.percent, 88.8888888889)

    def test_long_charge_and_partial_discharge_use_highest_ten_points(self):
        meter = BatteryWindow(15000)
        charge = 0
        for index, soc in enumerate(range(40, 81, 5)):
            if index:
                charge += 0.45 if soc <= 70 else 0.5
            self.assertIsNone(meter.update(BatterySample(index * 60, soc, charge, 0)))

        self.assertEqual(meter.status, "waiting_for_discharge")
        self.assertIsNone(meter.update(BatterySample(540, 80, charge, 0.04)))
        self.assertIsNone(meter.update(BatterySample(600, 76, charge, 0.36)))
        self.assertIsNone(meter.update(BatterySample(630, 73, charge, 0.63)))
        result = meter.update(BatterySample(660, 70, charge, 0.9))
        self.assertIsNotNone(result)
        self.assertEqual((result.lower_soc, result.upper_soc), (70, 80))
        self.assertAlmostEqual(result.charged_kwh, 1.0)
        self.assertAlmostEqual(result.discharged_kwh, 0.9)
        self.assertIsNone(meter.update(BatterySample(720, 65, charge, 1.35)))

    def test_short_reversal_starts_a_new_charging_window(self):
        meter = BatteryWindow(15000)
        samples = (
            (40, 0.0, 0.0),
            (45, 0.5, 0.0),
            (50, 1.0, 0.0),
            (46, 1.0, 0.4),
            (51, 1.5, 0.4),
            (56, 2.0, 0.4),
            (51, 2.0, 0.85),
            (46, 2.0, 1.3),
        )
        for index, (soc, charged, discharged) in enumerate(samples):
            result = meter.update(BatterySample(index * 60, soc, charged, discharged))
            if index < len(samples) - 1:
                self.assertIsNone(result)
        self.assertIsNotNone(result)
        self.assertEqual((result.lower_soc, result.upper_soc), (46, 56))
        self.assertAlmostEqual(result.percent, 90)

    def test_missing_data_and_bad_counter_values_discard_the_measurement(self):
        for charged, discharged in ((105, 80), (99, 80), (100.2, 0)):
            with self.subTest(charged=charged, discharged=discharged):
                meter = BatteryWindow(15000)
                meter.update(BatterySample(0, 50, 100, 80))
                meter.update(BatterySample(120, 51, 100.1, 80))
                self.assertEqual(meter.status, "charging")
                self.assertIsNone(
                    meter.update(BatterySample(240, 53, charged, discharged))
                )
                self.assertEqual(meter.status, "invalid_cycle")
                self.assertIsNone(meter.update(None))
                self.assertEqual(meter.status, "waiting_for_data")

    def test_discharge_without_matching_charge_is_ignored(self):
        meter = BatteryWindow(15000)
        for index, soc in enumerate((60, 58, 56, 54, 52, 50)):
            self.assertIsNone(
                meter.update(BatterySample(index * 120, soc, 100, 80 + index * 0.32))
            )
        self.assertEqual(meter.status, "waiting_for_charge")

    def test_heating_distinguishes_temperature_response_and_cop(self):
        room = HeatingWindow(60)
        heat = HeatingWindow(60, cumulative_output=True)
        for seconds in range(0, 66, 5):
            room_value = room.update(
                HeatingSample(seconds, seconds / 120, 20 + seconds / 60)
            )
            cop = heat.update(HeatingSample(seconds, seconds / 120, seconds / 40))
            if seconds < 60:
                self.assertIsNone(room_value)
                self.assertIsNone(cop)
        self.assertAlmostEqual(room_value, 2)
        self.assertAlmostEqual(cop, 3)
        self.assertIsNone(room.update(HeatingSample(70, 0.01, 21.1)))
        self.assertIsNone(heat.update(HeatingSample(70, 0.6, 0.01)))
