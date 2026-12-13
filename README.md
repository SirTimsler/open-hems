# Open HEMS

<img src="custom_components/open_hems/brand/icon.png" width="96" height="96" alt="Open HEMS icon">

Open HEMS is a Home Assistant integration for monitoring solar generation, battery power and grid flow. It recommends when to start a washing machine based on measured PV surplus. It also monitors per-phase current at the service entrance and controls flexible loads and EV charging based on available current and electricity prices.

[Deutsche Anleitung](docs/ANLEITUNG.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## Install with HACS

Requires **Home Assistant Core 2025.12.5 or later** and a configured [HACS installation](https://www.hacs.xyz/docs/use/download/download/).

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SirTimsler&repository=open-hems&category=integration)

1. In the [HACS dashboard](https://www.hacs.xyz/docs/faq/custom_repositories/), open **⋮ → Custom repositories** and add `https://github.com/SirTimsler/open-hems` as an **Integration**. If Open HEMS appears in the HACS catalogue, select it directly.
2. Download **Open HEMS** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**, select **Open HEMS** and map your source entities.

For a manual installation, copy `custom_components/open_hems` into your Home Assistant configuration directory at `custom_components/open_hems`. Restart Home Assistant and add the integration as described above.

## Energy costs and savings

Configure cumulative import and export meters and a feed-in rate under **Configuration → Energiekosten**. The overview shows metered net costs in CHF and estimates for PV, battery and managed load savings. The [German energy costs guide](docs/ENERGIEKOSTEN.md) explains comparison times, prices and data coverage.

## System overview

Open **Open HEMS** in the Home Assistant sidebar using an administrator account. The page lists configured measurements and actuators, including their latest reported values and whether the readings are usable. For actuators, it shows the last command Open HEMS sent and whether Home Assistant reported the matching state. Missing measurements and failed or unconfirmed commands are highlighted. The page is added automatically with the integration and refreshes every five seconds.

## Configure in the sidebar

Open **Open HEMS → Configuration** to set up the service entrance, rules, loads, measurement points, PV forecasts, battery charging, custom formulas, inputs, outputs and electricity tariffs. Equipment groups are reflected in the overview. Per-phase control requires explicit confirmation of the physical phase mapping. See the [German configuration guide](docs/KONFIGURATION.md).

## Configure your inputs

| Input | What to select |
| --- | --- |
| PV power | Add one or more instantaneous PV generation sensors in W or kW. Open HEMS uses their total. |
| Grid power | Signed net power at the grid connection point in W or kW. Set the sign option so that positive means import. |
| Battery power | For installations with a battery, select signed battery power in W or kW. Set the sign option so that positive means discharge. |
| Battery state of charge | Percentage for battery charging control. |
| PV forecast | Optional forecast power for the current interval in W or kW and forecast energy remaining today in Wh or kWh. |
| Binary inputs | Optional binary Home Assistant entities for rule conditions. Configure each contact as normally open or normally closed. |

A source integration supplies the entities. Open HEMS uses their most recently reported state. The live sensors and lockout input must report at least every 120 seconds, including when their value stays constant. The forecast has a two-hour freshness limit. With neither battery sensor configured, Open HEMS assumes the installation has no battery. To change inputs, use **Reconfigure** in the integration menu.

**Measured PV surplus** is the measured export minus any positive battery discharge, bounded between zero and the measured PV generation. **Available flexible power** can also include an estimate based on the PV forecast near the configured export limit. The limit is used for this estimate. Set it to `0` if unused.

The washing machine recommendation turns on after the configured continuous period with sufficient **measured** surplus. Open HEMS creates the optional notification in Home Assistant and dismisses it when the window closes. Both transitions emit `open_hems_advisory` for automations. Events include the entry ID, the load `washing_machine` and the boolean `recommended`.

## PV forecasts

Open **PV-Prognosen** in the Open HEMS configuration. Add each existing Forecast.Solar entry or select forecast sensors manually. The integration sums all assigned sources for current power, remaining yield today and tomorrow's yield. Together with existing Forecast.Solar entries that support the forecast action, tomorrow's yield sensor also exposes hourly average power. See the [German configuration guide](docs/KONFIGURATION.md#pv-prognosen).

## Efficiency

Open **Open HEMS → Configuration → Efficiency** to build formulas from live entity states, numeric constants, operators and parentheses. Drag blocks or use their arrow buttons to reorder them. Each saved formula appears in the system overview and as a Home Assistant sensor. See the [formula guide](docs/WIRKUNGSGRAD.md) for inverter, battery and heating examples.

**Updating from before 0.12.0.** After the HACS update and Home Assistant restart, Open HEMS removes the old efficiency profiles, their entities and the old module's stored measurement data. Battery control and discharge profiles are retained. Update any dashboard or automation references to an old efficiency sensor to point to the new formula sensor.

## Fronius battery charging

The **Batterie** configuration tab lets you set an upper state of charge for PV charging and a lower state of charge for household discharge. You can require minimum PV surplus, PV generation, or both. Open HEMS controls the Fronius battery mode and grid charge permission using Home Assistant entities. The overview shows the active phase and the reason for each decision. See the [battery configuration guide](docs/KONFIGURATION.md#batterie-mit-pv-laden-und-für-den-hausverbrauch-entladen).

## Load management and electricity tariffs

Choose **JSON / VSE-Standard** to import published Swiss tariff products. The panel shows current and upcoming prices, components and a 48-hour chart. The [Swiss tariff guide](docs/STROMTARIFE.md) covers the TBW example, HACS setup, price validation and fallback behaviour.

Open **Configure** on the integration to enter the main fuse rating and select the current sensors at the service entrance. Start with a Home Assistant alert and optionally select loads to shed. Use a Home Assistant charge-enable switch, current setpoint and measured charging currents for dynamic wallbox control. Manufacturer integrations and Home Assistant Modbus can supply these entities.

Select a tariff sensor or a JSON tariff API to see the current price and plan a shared daily window for flexible loads. The integration checks the phase currents and applies the configured input permission rules before enabling loads. See the [German setup guide](docs/LASTMANAGEMENT.md) for prerequisites, wiring-independent configuration and the price format.

## Upgrade from 0.2

The integration migrates existing entries and keeps registered entity IDs. If version 0.2 was connected to an external switching path, check the former request bit and related automations at the installation before upgrading. Version 0.9.1 converts configured input restrictions into ordinary permission rules and retires the old diagnostic entities.

## Roadmap

Planned work includes cost comparisons for using or exporting energy.

## Support

Open a [GitHub issue](https://github.com/SirTimsler/open-hems/issues/new/choose) with your versions and relevant source readings. For security issues, use the [private reporting instructions](SECURITY.md).
