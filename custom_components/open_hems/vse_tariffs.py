"""Read and resolve the VSE TariffSubmission (Tariff Retrieval API 1.0.1)."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
from itertools import pairwise
from zoneinfo import ZoneInfo

from .load_management import PriceSlot, two_rate_level

ZONE = ZoneInfo("Europe/Zurich")
KINDS = ("electricity", "grid", "metering", "regional_fees")
MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]
DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
ZERO = Decimal(0)
# Labels help suggest a pairing. The saved selection always uses the source's
# actual names and customer groups, and ambiguous pairings require confirmation.
_COMPONENT_WORDS = re.compile(
    r"\b(energielieferung|energie|energy|énergie|energia|electricity|"
    r"netznutzung|netz|grid|réseau|rete|messtarif|messwesen|messung|"
    r"metering|mesure|misura|abgaben|taxes|fees|tasse)\b",
    re.IGNORECASE,
)


class TariffError(ValueError):
    """A tariff document cannot be used as configured."""


def _require(condition, message):
    if not condition:
        raise TariffError(message)


def _name(value):
    _require(
        isinstance(value, str) and 0 < len(value.strip()) <= 400,
        "Ein Tarifname oder eine Kundengruppe fehlt.",
    )
    return value.strip()


def _amount(value):
    _require(type(value) in (int, float, Decimal), "Ungültiger numerischer Preis.")
    try:
        price = Decimal(str(value))
    except InvalidOperation as error:
        raise TariffError("Ungültiger numerischer Preis.") from error
    _require(price.is_finite() and 0 <= price <= 1_000_000, "Ungültiger VSE-Preis.")
    return price


def _date(value):
    _require(
        isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)),
        "Ungültiges Tarifdatum.",
    )
    try:
        day = date.fromisoformat(value)
    except ValueError as error:
        raise TariffError("Ungültiges Tarifdatum.") from error
    _require(
        1900 <= day.year <= 9998, "Tarifdatum ausserhalb des unterstützten Bereichs."
    )
    return day


def _minute(value):
    _require(
        isinstance(value, str)
        and bool(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value)),
        "Ungültige Tarifzeit.",
    )
    return int(value[:2]) * 60 + int(value[3:])


def _indexes(raw, choices):
    if raw is None or raw == []:
        return frozenset(range(len(choices)))
    _require(
        isinstance(raw, list) and all(isinstance(v, str) and v in choices for v in raw),
        "Unbekannter Monat oder Wochentag im Tarif.",
    )
    return frozenset(choices.index(value) for value in raw)


def _local_edge(day, minute):
    wall = datetime.combine(day, time.min) + minute * MINUTE
    for fold in (0, 1):
        candidate = wall.replace(tzinfo=ZONE, fold=fold).astimezone(UTC)
        if candidate.astimezone(ZONE).replace(tzinfo=None) == wall:
            yield candidate


def day_start(day):
    return datetime.combine(day, time.min, ZONE).astimezone(UTC)


@dataclass(frozen=True)
class Band:
    months: frozenset[int]
    weekdays: frozenset[int]
    start: int
    end: int
    rate: Decimal

    @classmethod
    def parse(cls, row, units, factor):
        _require(
            isinstance(row, dict) and row.get("priceUnit") in units,
            "Fehlende oder ungültige Preiseinheit.",
        )
        start, end = _minute(row.get("from")), _minute(row.get("to"))
        if end in (0, 1439):
            end = 1440
        _require(start < end, "Ungültiges oder überlappendes Tarifzeitfenster.")
        days = row.get("weekdays")
        if isinstance(days, list):
            days = ["Su" if day == "So" else day for day in days]
        return cls(
            _indexes(row.get("months"), MONTHS),
            _indexes(days, DAYS),
            start,
            end,
            _amount(row.get("price")) * factor,
        )


@dataclass(frozen=True)
class Series:
    name: str
    unit: str
    calendar: dict[tuple[int, int], tuple[Band, ...]]

    def on(self, day):
        return self.calendar.get((day.month - 1, day.weekday()), ())


def _series(name, rows, units, factor, *, complete=True):
    _require(isinstance(rows, list) and 0 < len(rows) <= 672, "Preiszeiten fehlen.")
    bands = tuple(Band.parse(row, units, factor) for row in rows)
    unit = rows[0]["priceUnit"]
    _require(
        all(row["priceUnit"] == unit for row in rows),
        "Gemischte Einheiten innerhalb einer Tarifkomponente.",
    )
    calendar = {}
    for month in range(12):
        for weekday in range(7):
            active = sorted(
                (
                    band
                    for band in bands
                    if month in band.months and weekday in band.weekdays
                ),
                key=lambda band: band.start,
            )
            merged = []
            for band in active:
                if merged and band.start < merged[-1].end:
                    previous = merged[-1]
                    _require(
                        band.rate == previous.rate,
                        f"Widersprüchliche Preiszeiten bei {name}.",
                    )
                    merged[-1] = replace(previous, end=max(previous.end, band.end))
                else:
                    merged.append(band)
            if complete and merged:
                _require(
                    merged[0].start == 0
                    and merged[-1].end == 1440
                    and all(a.end == b.start for a, b in pairwise(merged)),
                    f"Lücke in den Preiszeiten bei {name}.",
                )
            if merged:
                calendar[month, weekday] = tuple(merged)
    return Series(name, unit, calendar)


@dataclass(frozen=True)
class Charge:
    name: str
    rate: Decimal
    unit: str

    def json(self):
        return {"name": self.name, "price": float(self.rate), "unit": self.unit}


def _charge(name, row, units, factor):
    _require(
        isinstance(row, dict) and row.get("priceUnit") in units,
        "Fehlende oder ungültige Einheit bei Grund- oder Leistungspreisen.",
    )
    return Charge(name, _amount(row.get("price")) * factor, row["priceUnit"])


def _product_name(row):
    return re.sub(
        r"\s+", " ", re.sub(r"\b(?:19|20)\d{2}\b", "", row["tariffName"])
    ).strip()


def _identity(row):
    parts = (
        row["tariffType"],
        _product_name(row).casefold(),
        row["customerType"].strip().casefold(),
        row.get("customerVoltageLevel"),
    )
    return sha256(repr(parts).encode()).hexdigest()[:24]


def _stem(row):
    return " ".join(
        sorted(_COMPONENT_WORDS.sub("", _product_name(row)).casefold().split())
    )


class Catalog:
    """Index provider records across tariff years without relying on local names."""

    def __init__(self, payload):
        _require(isinstance(payload, dict), "Die Datei ist kein VSE-Tarifdokument.")
        self.name = _name(payload.get("dsoName"))
        self.number = payload.get("dsoNumber")
        _require(
            type(self.number) is int and 10**10 <= self.number < 10**11,
            "Ungültige VSE-Netzbetreiber-ID.",
        )
        rows = payload.get("tariffs")
        _require(
            isinstance(rows, list) and 0 < len(rows) <= 1500, "Die Tarifliste fehlt."
        )
        self.groups = defaultdict(list)
        for row in rows:
            _require(
                isinstance(row, dict)
                and row.get("tariffType") in KINDS
                and row.get("tariffForm") in ("constant", "multilevel", "dynamic")
                and isinstance(row.get("prices"), dict),
                "Unbekannte VSE-Tarifstruktur.",
            )
            _name(row.get("tariffName"))
            _name(row.get("customerType"))
            level = row.get("customerVoltageLevel")
            _require(
                level is None or type(level) is int and 2 <= level <= 7,
                "Ungültige Netzebene.",
            )
            start, end = _date(row.get("startDate")), _date(row.get("endDate"))
            _require(start <= end, "Ungültige Tarifgültigkeit.")
            self.groups[_identity(row)].append(row)
        for group in self.groups.values():
            group.sort(key=lambda row: row["startDate"])

    def suggest(self, primary):
        if primary not in self.groups:
            return {}
        anchor = self.groups[primary][-1]
        result = {anchor["tariffType"]: primary}
        for kind in KINDS:
            if kind in result:
                continue
            same_group = [
                (key, rows[-1])
                for key, rows in self.groups.items()
                if rows[-1]["tariffType"] == kind
                and rows[-1]["customerType"] == anchor["customerType"]
            ]
            matched = [key for key, row in same_group if _stem(row) == _stem(anchor)]
            if len(matched) == 1:
                result[kind] = matched[0]
            elif not matched and len(same_group) == 1:
                result[kind] = same_group[0][0]
        return result

    def describe(self):
        groups, municipalities, cantons = [], {}, set()
        for key, entries in self.groups.items():
            row = entries[-1]
            groups.append(
                {
                    "id": key,
                    "name": _product_name(row),
                    "type": row["tariffType"],
                    "customer": row["customerType"],
                    "level": row.get("customerVoltageLevel"),
                    "standard": row.get("standardBasegroup") is True,
                    "note": str(row.get("comment") or "")[:200],
                    "from": entries[0]["startDate"],
                    "until": row["endDate"],
                    "suggestions": self.suggest(key)
                    if row["tariffType"] in ("electricity", "grid")
                    else {},
                }
            )
            for entry in entries:
                for item in _tax_rows(entry["prices"], "municipalityTaxes"):
                    number = item.get("municipalityNumber")
                    if type(number) is int:
                        municipalities[number] = str(
                            item.get("municipalityName", number)
                        )
                for item in _tax_rows(entry["prices"], "cantonalTaxes"):
                    if isinstance(canton := item.get("cantonName"), str):
                        cantons.add(canton)
        return {
            "name": self.name,
            "number": self.number,
            "products": groups,
            "municipalities": municipalities,
            "cantons": sorted(cantons),
        }

    def selected(self, config):
        _require(
            config.get("operator") == self.number,
            "Die Netzbetreiber-ID stimmt nicht überein.",
        )
        selection = config.get("components", {})
        rows = []
        for kind, key in selection.items():
            if not key:
                continue
            group = self.groups.get(key, [])
            _require(
                group and group[0]["tariffType"] == kind,
                f"Die ausgewählte Komponente {kind} fehlt oder wurde umbenannt.",
            )
            rows.extend(group)
        _require(rows, "Tarifprodukt und Preiskomponenten zuerst auswählen.")
        return rows


def _tax_rows(prices, field):
    rows = prices.get(field, [])
    _require(
        isinstance(rows, list)
        and len(rows) <= 250
        and all(isinstance(row, dict) for row in rows),
        "Ungültige Abgabenliste.",
    )
    return rows


def _local_fees(prices, config, factor):
    fees, fixed = [], []
    for field, prefix, number_key, setting, unit_label in (
        (
            "municipalityTaxes",
            "municipality",
            "municipalityNumber",
            "municipality",
            "Gemeindeabgabe",
        ),
        ("cantonalTaxes", "canton", "cantonName", "canton", "Abgaben und Zuschläge"),
    ):
        if prefix == "canton" and config.get("fees_in_grid"):
            continue
        rows = _tax_rows(prices, field)
        if not rows:
            continue
        keys = {
            row.get(number_key)
            for row in rows
            if type(row.get(number_key)) is (int if prefix == "municipality" else str)
        }
        _require(
            all(
                type(row.get(number_key)) is (int if prefix == "municipality" else str)
                for row in rows
            ),
            "Ungültiger Ort einer Abgabe.",
        )
        chosen = config.get(setting)
        if chosen is None and len(keys) == 1:
            chosen = next(iter(keys))
        _require(chosen is not None, "Gemeinde oder Kanton für die Abgaben auswählen.")
        _require(
            chosen in keys or prefix == "municipality" and chosen == 0,
            "Der gewählte Ort passt nicht zu den publizierten Abgaben.",
        )
        seen = set()
        for row in rows:
            if row[number_key] != chosen:
                continue
            name = row.get(f"{prefix}Comment") or unit_label
            name = _name(name)
            _require(name.casefold() not in seen, f"Mehrdeutige Abgabe: {name}.")
            seen.add(name.casefold())
            if (part := row.get(f"{prefix}Energy")) is not None:
                fees.append(_series(name, part, ("CHF/kWh",), factor))
            if (part := row.get(f"{prefix}Base")) is not None:
                fixed.append(_charge(name, part, ("CHF/M", "CHF"), factor))
            _require(
                f"{prefix}Energy" in row or f"{prefix}Base" in row,
                "Preis einer publizierten Abgabe fehlt.",
            )
    return fees, fixed


@dataclass(frozen=True)
class Tariff:
    kind: str
    label: str
    start: date
    end: date
    energy: tuple[Series, ...]
    fixed: tuple[Charge | Series, ...]
    dynamic: str | None = None
    factor: Decimal = Decimal(1)

    @classmethod
    def parse(cls, row, config):
        prices = row["prices"]
        kind = row["tariffType"]
        name = _name(row["tariffName"])
        factor = Decimal(1)
        if config["vat"] == "net":
            factor += Decimal(str(config["vat_rate"])) / 100
        energy, fixed = [], []
        dynamic = None
        if row["tariffForm"] == "dynamic":
            dynamic = prices.get("dynamic", {})
            _require(
                isinstance(dynamic, dict)
                and isinstance(dynamic.get("url"), str)
                and bool(dynamic["url"].strip()),
                "Dynamischer Tarif ohne Preis-URL.",
            )
            dynamic = dynamic["url"]
        if "base" in prices:
            fixed.append(_charge(name, prices["base"], ("CHF/M", "CHF"), factor))
        if "refundStorage" in prices:
            fixed.append(
                _charge(
                    "Rückerstattung Netznutzung Speicher",
                    prices["refundStorage"],
                    ("CHF/kWh",),
                    factor,
                )
            )
        for field, units in (
            ("power", ("CHF/kW/M", "CHF/kW/Y", "CHF/kW")),
            ("reactivePower", ("CHF/kVarh",)),
        ):
            if field in prices:
                fixed.append(
                    _series(name, prices[field], units, factor, complete=False)
                )
        if kind == "regional_fees":
            _require(
                bool(prices.get("municipalityTaxes") or prices.get("cantonalTaxes")),
                f"Publizierte Abgaben fehlen bei {name}.",
            )
            fees, base = _local_fees(prices, config, factor)
            energy.extend(fees)
            fixed.extend(base)
        elif "energy" in prices and dynamic is None:
            energy.append(_series(name, prices["energy"], ("CHF/kWh",), factor))
        elif dynamic is None:
            _require(kind == "metering" and fixed, f"Arbeitspreis fehlt bei {name}.")
        # refundStorage is a grid-use reimbursement, not a PV feed-in rate.
        return cls(
            kind,
            name,
            _date(row["startDate"]),
            _date(row["endDate"]),
            tuple(energy),
            tuple(fixed),
            dynamic,
            factor,
        )


@dataclass(frozen=True)
class RatedSlot(PriceSlot):
    parts: tuple[Charge, ...]
    labels: tuple[str, ...]


class Book:
    """A confirmed product with dated components and optional sourced intervals."""

    def __init__(self, rows, config, dynamic=None):
        self.by_type = defaultdict(list)
        self.dynamic = dynamic or {}
        for row in rows:
            tariff = Tariff.parse(row, config)
            self.by_type[tariff.kind].append(tariff)
        for group in self.by_type.values():
            group.sort(key=lambda price: price.start)
            _require(
                all(a.end < b.start for a, b in pairwise(group)),
                "Die Gültigkeitszeiträume eines Tarifbestandteils überschneiden sich.",
            )
            for tariff in group:
                for series in tariff.energy:
                    current = tariff.start
                    # Every possible month/weekday is seen in a little over a year.
                    last = min(tariff.end, current + 400 * DAY)
                    while current <= last:
                        _require(
                            (current.month - 1, current.weekday()) in series.calendar,
                            f"Ein Preistag fehlt bei {series.name}: {current}.",
                        )
                        current += DAY
        self.kinds = tuple(self.by_type)
        self.complete = all(
            kind in self.kinds for kind in ("electricity", "grid")
        ) and ("regional_fees" in self.kinds or config.get("fees_confirmed", False))
        self._cached_day = lru_cache(maxsize=12)(self._day)
        self._rate_levels = lru_cache(maxsize=12)(self._scheduled_rates)
        self.next_change = lru_cache(maxsize=12)(self._next_change)
        self.period_start = lru_cache(maxsize=12)(self._period_start)

    def active(self, day):
        return tuple(
            value
            for group in self.by_type.values()
            for value in group
            if value.start <= day <= value.end
        )

    def _scheduled_rates(self, day: date) -> set[float]:
        tariffs = self.active(day)
        if not self.complete or len(tariffs) != len(self.kinds) or any(
            tariff.dynamic for tariff in tariffs
        ):
            return set()

        # Take the entire weekly pattern for the active tariff month. A weekend
        # can have only one price even though the tariff has two price levels.
        rates = set()
        for weekday in range(7):
            bands = [
                part.calendar.get((day.month - 1, weekday), ())
                for tariff in tariffs
                for part in tariff.energy
            ]
            edges = sorted({0, *(band.start for series in bands for band in series)})
            for minute in edges:
                current = [
                    band.rate
                    for series in bands
                    for band in series
                    if band.start <= minute < band.end
                ]
                if not current or len(current) != len(bands):
                    return set()
                rates.add(float(sum(current, ZERO)))
                if len(rates) > 2:
                    return set()
        return rates

    def tariff_level(self, now: datetime, price: float | None) -> str | None:
        """Use the active season and recognise exactly two stable price levels."""
        if price is None:
            return None
        return two_rate_level(price, self._rate_levels(now.astimezone(ZONE).date()))

    def coverage(self, day):
        """Find the continuous date span of the complete selected component set."""
        limits = []
        for group in self.by_type.values():
            for index, part in enumerate(group):
                if part.start <= day <= part.end:
                    first, last = part.start, part.end
                    for older in reversed(group[:index]):
                        if older.end + DAY != first:
                            break
                        first = older.start
                    for newer in group[index + 1 :]:
                        if last + DAY != newer.start:
                            break
                        last = newer.end
                    limits.append((first, last))
                    break
        if limits and len(limits) == len(self.kinds):
            return max(first for first, _ in limits), min(last for _, last in limits)
        return None

    def _day(self, day):
        tariffs = self.active(day)
        if len(tariffs) != len(self.kinds) or not tariffs:
            return ()
        series = [
            (price.name, price.on(day)) for tariff in tariffs for price in tariff.energy
        ]
        dynamic = [
            (tariff, self.dynamic.get(f"{tariff.kind} {tariff.dynamic}", ()))
            for tariff in tariffs
            if tariff.dynamic
        ]
        start, end = day_start(day), day_start(day + DAY)
        edges = {start, end}
        for _, bands in series:
            for band in bands:
                edges.update(_local_edge(day, band.start))
                edges.update(_local_edge(day, band.end))
        # At the Swiss clock change, wall times can jump across a band boundary.
        hour = timedelta(hours=1)
        cursor = start + hour
        while cursor < end:
            if (
                cursor.astimezone(ZONE).utcoffset()
                != (cursor - MINUTE).astimezone(ZONE).utcoffset()
            ):
                edges.add(cursor)
            cursor += hour
        for _, slots in dynamic:
            for slot in slots:
                if slot.start < end and start < slot.end:
                    edges.update((max(start, slot.start), min(end, slot.end)))
        labels = tuple(
            tariff.label for tariff in tariffs if tariff.kind in ("electricity", "grid")
        )
        resolved = []
        for left, right in pairwise(sorted(edges)):
            wall = left.astimezone(ZONE)
            minute = wall.hour * 60 + wall.minute
            rates = [
                Charge(name, band.rate, "CHF/kWh")
                for name, bands in series
                for band in bands
                if band.start <= minute < band.end
            ]
            if len(rates) != len(series):
                continue
            for tariff, slots in dynamic:
                slot = next(
                    (slot for slot in slots if slot.start <= left < slot.end), None
                )
                if slot is None:
                    break
                rates.append(
                    Charge(
                        tariff.label,
                        Decimal(str(slot.price)) * tariff.factor,
                        "CHF/kWh",
                    )
                )
            else:
                if rates:
                    resolved.append(
                        RatedSlot(
                            left,
                            right,
                            float(sum((rate.rate for rate in rates), ZERO)),
                            tuple(rates),
                            labels,
                        )
                    )
        return tuple(resolved)

    def slots(self, start, end):
        if end <= start:
            return ()
        day = start.astimezone(ZONE).date()
        last = (end - timedelta(microseconds=1)).astimezone(ZONE).date()
        result = []
        while day <= last:
            result.extend(
                slot
                for slot in self._cached_day(day)
                if slot.start < end and start < slot.end
            )
            day += DAY
        return tuple(result)

    def _period_start(self, current: RatedSlot) -> datetime:
        return self._period_edge(current, forward=False)[0]

    def _next_change(self, current: RatedSlot) -> tuple[datetime, float | None]:
        return self._period_edge(current, forward=True)

    def _period_edge(
        self, current: RatedSlot, *, forward: bool
    ) -> tuple[datetime, float | None]:
        """Follow adjacent identical components, stopping at gaps in either direction."""
        cursor = current.end if forward else current.start
        while True:
            probe = cursor if forward else cursor - timedelta(microseconds=1)
            day = probe.astimezone(ZONE).date()
            slots = self._cached_day(day)
            for slot in slots if forward else reversed(slots):
                if (forward and slot.end <= cursor) or (
                    not forward and slot.start >= cursor
                ):
                    continue
                if (slot.start if forward else slot.end) != cursor:
                    return cursor, None
                if slot.price != current.price or slot.parts != current.parts:
                    return cursor, slot.price
                cursor = slot.end if forward else slot.start
            if cursor != day_start(day + DAY if forward else day) or not slots:
                return cursor, None

            # Skip long flat schedules without iterating years of calendar days.
            # Dynamic series must always be checked for missing readings.
            tariffs = self.active(day)
            if any(row.dynamic for row in tariffs):
                continue
            series = [part for row in tariffs for part in row.energy]
            if all(
                len({band.rate for bands in part.calendar.values() for band in bands})
                == 1
                for part in series
            ):
                boundary = (
                    min(row.end for row in tariffs) + DAY
                    if forward
                    else max(row.start for row in tariffs)
                )
                cursor = day_start(boundary)

    def separate_charges(self, now):
        local = now.astimezone(ZONE)
        minute = local.hour * 60 + local.minute
        rows = []
        for tariff in self.active(local.date()):
            for part in tariff.fixed:
                if isinstance(part, Charge):
                    if part.rate:
                        rows.append(part.json())
                else:
                    rows.extend(
                        Charge(part.name, band.rate, part.unit).json()
                        for band in part.on(local.date())
                        if band.start <= minute < band.end
                    )
        return rows
