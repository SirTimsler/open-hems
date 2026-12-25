"""Schedule the VSE import and keep the price revisions used by Open HEMS."""

from __future__ import annotations

import json
from asyncio import Lock
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from ipaddress import ip_address
from itertools import pairwise
from math import isfinite
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, TCPConnector, ThreadedResolver
from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .load_management import PriceSlot, price_slots
from .tariff_source import async_fetch_document
from .vse_tariffs import DAY, ZONE, Book, Catalog, RatedSlot, TariffError, day_start

_FAILURES = (ClientError, TimeoutError, ValueError, RecursionError, UnicodeError)
_DYNAMIC_INTERVAL = timedelta(minutes=15)
_RETRY = timedelta(minutes=30)
_RETENTION = timedelta(days=400)
_MAX_CACHED_SLOTS = 2016
_DIRECTORY = "https://cached.lindas.admin.ch/query"
_PROFILE = (
    "operator",
    "components",
    "municipality",
    "canton",
    "vat",
    "vat_rate",
    "fees_in_grid",
    "fees_confirmed",
    "dynamic_url",
    "feed_url",
    "fallback",
)


def vse_store(hass, entry_id):
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.vse_tariffs", atomic_writes=True)


def public_https(url):
    """Require HTTPS and reject local host names and non-public IP literals."""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (
            parsed.scheme != "https"
            or not host
            or parsed.username
            or parsed.password
            or "@" in parsed.netloc
            or parsed.fragment
            or parsed.port not in (None, 443)
        ):
            return False
        try:
            return ip_address(host).is_global
        except ValueError:
            host = host.lower().rstrip(".")
            return "." in host and not host.endswith(
                (".local", ".localhost", ".internal", ".home.arpa")
            )
    except (TypeError, ValueError):
        return False


def _allowed_reference(url, config):
    # A document can refer to an endpoint on its own host. An external host
    # has to match the separately configured endpoint exactly.
    return public_https(url) and (
        urlsplit(url).hostname == urlsplit(config["url"]).hostname
        or url == config.get("dynamic_url")
    )


class PublicResolver(ThreadedResolver):
    """Keep externally published documents from reaching the local network."""

    async def resolve(self, host, port=0, family=0):
        addresses = await super().resolve(host, port, family)
        if not addresses or any(
            not ip_address(row["host"].split("%", 1)[0]).is_global for row in addresses
        ):
            raise OSError("External tariff host must resolve to a public address")
        return addresses


async def async_public_document(hass, url):
    if not public_https(url):
        raise TariffError("Öffentliche HTTPS-Adresse ohne Anmeldedaten angeben.")
    async with ClientSession(
        connector=TCPConnector(resolver=PublicResolver())
    ) as session:
        return await async_fetch_document(hass, url, session=session)


def interval_prices(payload, kind):
    """Recognise Open HEMS intervals and the MTD timestamp/unit representation."""
    raw = payload.get("prices") if isinstance(payload, dict) else None
    if (
        isinstance(raw, list)
        and raw
        and isinstance(raw[0], dict)
        and "start_timestamp" in raw[0]
        and kind in ("electricity", "grid")
    ):
        converted = []
        for row in raw:
            if not isinstance(row, dict):
                return ()
            values = row.get(kind, row.get("energy") if kind == "electricity" else None)
            if not isinstance(values, list):
                return ()
            amounts = [
                entry.get("value")
                for entry in values
                if isinstance(entry, dict) and entry.get("unit") == "CHF_kWh"
            ]
            if len(amounts) != 1 or type(amounts[0]) not in (int, float):
                return ()
            converted.append(
                {
                    "start": row.get("start_timestamp"),
                    "end": row.get("end_timestamp"),
                    "price": amounts[0],
                }
            )
        raw = converted
    return price_slots(raw)


def _updated_intervals(old, new, now):
    """Keep still valid known prices when a feed's horizon temporarily shrinks."""
    edges = sorted(
        {
            edge
            for slot in (*old, *new)
            if slot.end > now
            for edge in (max(now, slot.start), slot.end)
        }
    )
    result = []
    for left, right in pairwise(edges):
        slot = next((slot for slot in new if slot.start <= left < slot.end), None)
        if slot is None:
            slot = next((slot for slot in old if slot.start <= left < slot.end), None)
        if slot is None:
            continue
        if result and result[-1].end == left and result[-1].price == slot.price:
            result[-1] = PriceSlot(result[-1].start, right, slot.price)
        else:
            result.append(PriceSlot(left, right, slot.price))
    return tuple(result)


def _profile(config):
    return {key: config[key] for key in _PROFILE if key in config}


def _slot_data(slots):
    return [
        {
            "start": slot.start.isoformat(),
            "end": slot.end.isoformat(),
            "price": slot.price,
        }
        for slot in slots
    ]


def _clip(slots, start, end):
    return tuple(
        PriceSlot(max(slot.start, start), min(slot.end, end), slot.price)
        for slot in slots
        if slot.start < end and start < slot.end
    )


@dataclass(frozen=True)
class Revision:
    start: datetime
    book: Book
    feed: tuple[PriceSlot, ...]
    saved: dict

    @classmethod
    def parse(cls, saved, rows):
        config = saved["profile"]
        dynamic = {
            url: price_slots(raw, max_slots=_MAX_CACHED_SLOTS)
            for url, raw in saved["dynamic"].items()
        }
        return cls(
            datetime.fromisoformat(saved["start"]),
            Book(rows, config, dynamic),
            price_slots(saved["feed"], max_slots=_MAX_CACHED_SLOTS),
            saved,
        )


def _load_store(saved):
    if not saved:
        return [], {}, None, None
    records = saved.get("records", {})
    revisions = [
        Revision.parse(row, records[row["records"]]) for row in saved.get("history", [])
    ]
    last = saved.get("last_success")
    return (
        revisions,
        records,
        datetime.fromisoformat(last) if last else None,
        saved.get("source"),
    )


async def async_catalog(hass, url):
    raw = await async_public_document(hass, url)
    return await hass.async_add_executor_job(Catalog, raw)


async def async_discover_url(hass, name, current, now):
    """Find an unambiguous directory URL for the confirmed provider name."""
    if not name:
        return None
    year = now.astimezone(ZONE).year
    literal = json.dumps(name.strip().lower(), ensure_ascii=False)
    query = f"""
PREFIX d: <https://energy.ld.admin.ch/elcom/electricityprice/dimension/>
PREFIX cube: <https://cube.link/>
PREFIX schema: <http://schema.org/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT DISTINCT ?url WHERE {{
  <https://energy.ld.admin.ch/elcom/electricityprice>
    cube:observationSet/cube:observation ?obs .
  VALUES ?year {{ "{year}"^^xsd:gYear "{year + 1}"^^xsd:gYear }}
  ?obs d:period ?year ; d:operator/schema:name ?name ; d:urltr ?url .
  FILTER(LCASE(STR(?name)) = {literal})
}} LIMIT 12"""
    data = await async_fetch_document(
        hass,
        _DIRECTORY,
        limit=32768,
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
    )
    values = {
        str(row.get("url", {}).get("value", "")) for row in data["results"]["bindings"]
    }
    if len(values) == 1:
        (url,) = values
        if url != current and public_https(url):
            return url
    return None


def _chart_slots(
    slots: tuple[RatedSlot, ...], start: datetime, end: datetime
) -> list[PriceSlot]:
    result: list[PriceSlot] = []
    for slot in _clip(slots, start, end):
        if result and result[-1].end == slot.start and result[-1].price == slot.price:
            slot = PriceSlot(result.pop().start, slot.end, slot.price)
        result.append(slot)
    return result


def _status_window(slots, now, end):
    cursor = now
    low = high = None
    cheapest = None
    gap = False
    for slot in slots:
        start, stop = max(now, slot.start), min(end, slot.end)
        if start >= stop:
            continue
        gap |= cursor < start
        cursor = stop
        if low is None or slot.price < low:
            low = slot.price
            cheapest = slot
        high = slot.price if high is None else max(high, slot.price)
    return low, high, cheapest, not gap and cursor >= end


class VseSource:
    """Refresh independently of the scheduler and retain the last accepted revision."""

    def __init__(self, hass, entry, config):
        self.hass = hass
        self.entry = entry
        self.config = config
        self.store = vse_store(hass, entry.entry_id)
        self.history = []
        self.records = {}
        self.last_success = None
        self.last_attempt = None
        self.catalog = None
        self.catalog_view = None
        self.activated = dt_util.utcnow()
        self.catalog_name = None
        self.error = None
        self.notice = None
        self.candidate = None
        self._fetch_lock = Lock()
        self._next_catalog = None
        self._next_dynamic = None
        self._next_directory = None
        self._cancel = None
        self._on_change = None
        self._closed = False
        self._notice_id = f"{DOMAIN}_vse_{entry.entry_id}"

    @property
    def latest(self):
        if self.history and self.history[-1].saved["profile"] == _profile(self.config):
            return self.history[-1]
        return None

    async def async_setup(self):
        try:
            saved = await self.store.async_load()
            history, records, last, name = await self.hass.async_add_executor_job(
                _load_store, saved
            )
        except (ValueError, TypeError, KeyError, OverflowError):
            self.error = "Gespeicherte Tarifdaten konnten nicht gelesen werden."
            return
        self.history, self.records, self.catalog_name = history, records, name
        self.last_success = last if self.latest else None

    @callback
    def start(self, on_change):
        self._on_change = on_change
        self._launch(self.async_refresh(force=True))

    @callback
    def _launch(self, work):
        self.entry.async_create_background_task(
            self.hass, work, "Open HEMS VSE tariffs"
        )

    async def async_close(self):
        self._closed = True
        if self._cancel:
            self._cancel()
        # An accepted refresh saves its revision before exposing it to consumers.
        async with self._fetch_lock:
            pass
        persistent_notification.async_dismiss(self.hass, self._notice_id)

    async def async_refresh(self, *, force=False):
        async with self._fetch_lock:
            if self._closed:
                return
            now = dt_util.utcnow()
            self.last_attempt = now
            poll = timedelta(hours=self.config.get("refresh_hours", 24))
            fetch_catalog = (
                force or self._next_catalog is None or now >= self._next_catalog
            )
            catalog_failed = False
            try:
                if fetch_catalog:
                    catalog = await async_catalog(self.hass, self.config["url"])
                    rows = await self.hass.async_add_executor_job(
                        catalog.selected, self.config
                    )
                else:
                    catalog = self.catalog
                    if catalog is None:
                        raise TariffError("Die Tarifdatei wurde noch nicht geladen.")
                    rows = await self.hass.async_add_executor_job(
                        catalog.selected, self.config
                    )
                await self._accept(catalog, rows)
            except _FAILURES as error:
                self.error = (
                    str(error)
                    if isinstance(error, TariffError)
                    else (
                        "Abruf fehlgeschlagen. Prüfe die Verbindung und das JSON-Format."
                    )
                )
                if fetch_catalog:
                    self._next_catalog = now + _RETRY
                    catalog_failed = True
            else:
                if fetch_catalog:
                    self._next_catalog = now + poll
            if self._closed:
                return
            self._next_dynamic = now + _DYNAMIC_INTERVAL
            await self._directory_if_needed(now, catalog_failed=catalog_failed)
            self._schedule(dt_util.utcnow())
            await self._changed()

    async def _accept(self, catalog, rows):
        profile = _profile(self.config)
        book = await self.hass.async_add_executor_job(Book, rows, profile)
        local_day = dt_util.utcnow().astimezone(ZONE).date()
        sources = {
            (tariff.kind, tariff.dynamic)
            for tariffs in book.by_type.values()
            for tariff in tariffs
            if tariff.dynamic
            and tariff.end >= local_day
            and tariff.start <= local_day + 3 * DAY
        }
        latest = self.latest
        previous_dynamic = latest.saved["dynamic"] if latest else {}
        previous_feed = latest.saved["feed"] if latest else []
        dynamic = {}
        feed = []
        messages = []
        payloads = {}
        now = dt_util.utcnow()
        for kind, url in sorted(sources):
            if self._closed:
                return
            reference = self.config.get("dynamic_url")
            fetch = (
                reference
                if reference and urlsplit(reference).hostname == urlsplit(url).hostname
                else url
            )
            key = f"{kind} {url}"
            previous = price_slots(
                previous_dynamic.get(key), max_slots=_MAX_CACHED_SLOTS
            )
            if not _allowed_reference(fetch, self.config):
                messages.append("Externe dynamische Preis-URL bestätigen.")
                continue
            try:
                if fetch not in payloads:
                    payloads[fetch] = await async_public_document(self.hass, fetch)
                slots = await self.hass.async_add_executor_job(
                    interval_prices, payloads[fetch], kind
                )
                if not slots:
                    raise TariffError("Keine gültigen dynamischen Preisintervalle.")
            except _FAILURES:
                messages.append(
                    "Dynamische Preisintervalle fehlen oder sind nicht abrufbar."
                )
                slots = ()
            dynamic[key] = await self.hass.async_add_executor_job(
                self._new_rates, previous, slots, now
            )
        if url := self.config.get("feed_url"):
            try:
                payload = await async_public_document(self.hass, url)
                slots = interval_prices(payload, "feed_in")
                if not slots:
                    raise TariffError("Keine gültigen Rücklieferintervalle.")
            except _FAILURES:
                messages.append(
                    "Die Rücklieferquelle liefert keine gültigen Preisintervalle."
                )
                slots = ()
            feed = await self.hass.async_add_executor_job(
                self._new_rates,
                price_slots(previous_feed, max_slots=_MAX_CACHED_SLOTS),
                slots,
                now,
            )
        if self._closed:
            return
        now = dt_util.utcnow()
        # Rows and interval data are stored separately. Repeated dynamic polls
        # don't replicate the static tariff file in the history.
        # Tariff metadata consists only of JSON scalar values and containers.
        identifier = await self.hass.async_add_executor_job(self._records_key, rows)
        content = {
            "records": identifier,
            "profile": profile,
            "dynamic": dynamic,
            "feed": feed,
        }
        history = self.history.copy()
        if latest is None or any(
            latest.saved[key] != value for key, value in content.items()
        ):
            snap = {**content, "start": now.isoformat()}
            revision = await self.hass.async_add_executor_job(
                Revision.parse, snap, rows
            )
            instant = now + timedelta(microseconds=1)
            # Keep a valid current price while a proposed revision does not cover it.
            if (
                latest
                and book.complete
                and not revision.book.slots(now, instant)
                and latest.book.slots(now, instant)
            ):
                raise TariffError(
                    "Der neue Tarif deckt den aktuellen Zeitpunkt nicht ab."
                )
            history.append(revision)
        cutoff = now - _RETENTION
        count = next(
            (index for index, row in enumerate(history) if row.start >= cutoff),
            len(history),
        )
        history = history[max(0, count - 1) :]
        records = {**self.records, identifier: rows}
        records = {
            row.saved["records"]: records[row.saved["records"]] for row in history
        }
        catalog_view = (
            await self.hass.async_add_executor_job(catalog.describe)
            if self.catalog is not catalog
            else self.catalog_view
        )
        await self.store.async_save(
            {
                "history": [row.saved for row in history],
                "records": records,
                "source": catalog.name,
                "last_success": now.isoformat(),
            }
        )
        self.history, self.records = history, records
        self.catalog_view = catalog_view
        self.catalog, self.catalog_name, self.last_success = catalog, catalog.name, now
        self.error = " ".join(dict.fromkeys(messages)) or None

    @staticmethod
    def _new_rates(previous, slots, now):
        start = day_start(now.astimezone(ZONE).date())
        end = start + 4 * DAY
        result = _updated_intervals(
            _clip(previous, start, end), _clip(slots, start, end), start
        )
        if len(result) > _MAX_CACHED_SLOTS:
            raise TariffError("Zu viele dynamische Preisintervalle.")
        return _slot_data(result)

    @staticmethod
    def _records_key(rows):
        return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    async def _directory_if_needed(self, now, *, catalog_failed):
        if self._next_directory is not None and now < self._next_directory:
            return
        if not catalog_failed and not self._future_missing(now):
            self.candidate = None
            return
        self._next_directory = now + DAY
        try:
            self.candidate = await async_discover_url(
                self.hass,
                self.catalog_name or self.config.get("name"),
                self.config["url"],
                now,
            )
        except (*_FAILURES, AttributeError, TypeError, KeyError):
            self.candidate = None

    def _future_missing(self, now):
        local = now.astimezone(ZONE).date()
        revision = self.latest
        span = revision.book.coverage(local) if revision else None
        return (
            span is None
            or (span[1].year == local.year and local.month >= 9)
            or span[1] < local + timedelta(days=60)
        )

    @callback
    def _schedule(self, now):
        if self._closed:
            return
        if self._cancel:
            self._cancel()
        next_poll = self._next_catalog or now + _RETRY
        latest = self.latest
        if self.config.get("feed_url") or (
            latest
            and any(
                row.dynamic for row in latest.book.active(now.astimezone(ZONE).date())
            )
        ):
            next_poll = min(next_poll, self._next_dynamic or now)
        segments = self._display_slots(now, now + 2 * DAY)
        next_change = next(
            (
                edge
                for slot in segments
                for edge in (slot.start, slot.end)
                if edge > now
            ),
            None,
        )
        boundary = min(next_poll, next_change) if next_change else next_poll

        @callback
        def wake(_when):
            if self._closed:
                return
            self._cancel = None
            if next_poll <= dt_util.utcnow():
                self._launch(self.async_refresh())
            else:
                self._launch(self._at_boundary())

        self._cancel = async_track_point_in_utc_time(self.hass, wake, boundary)

    async def _at_boundary(self):
        self._schedule(dt_util.utcnow())
        await self._changed()

    async def _changed(self):
        now = dt_util.utcnow()
        status = self.status(now)
        warning = None
        if status["state"] in ("missing", "fallback"):
            warning = "Kein gültiger importierter Strompreis. " + (
                "Der manuelle Ersatzwert ist aktiv."
                if status["state"] == "fallback"
                else "Preisabhängige Steuerungen sind gesperrt."
            )
        elif status["state"] == "partial":
            warning = (
                "Der Tarif ist unvollständig. Prüfe die ausgewählten Preiskomponenten."
            )
        elif status["future_missing"]:
            warning = "Die zukünftigen Tarifdaten fehlen oder laufen bald ab."
        if warning != self.notice:
            self.notice = warning
            if warning:
                persistent_notification.async_create(
                    self.hass,
                    warning,
                    title="Open HEMS – Stromtarife",
                    notification_id=self._notice_id,
                )
            else:
                persistent_notification.async_dismiss(self.hass, self._notice_id)
        if self._on_change and not self._closed:
            await self._on_change()

    def describe_catalog(self):
        return self.catalog_view

    def _display_slots(self, start, end):
        revision = self.latest
        return revision.book.slots(start, end) if revision else ()

    def planning(self, now):
        local_day = now.astimezone(ZONE).date()
        start, end = day_start(local_day), day_start(local_day + DAY)
        revision = self.latest
        return (
            revision.book.slots(start, end)
            if revision and revision.book.complete
            else ()
        )

    def fallback(self):
        value = self.config.get("fallback")
        return value if value is not None and isfinite(value) else None

    def accounting(self, start, end, *, feed=False):
        if end <= start:
            return ()
        out = []
        if not feed and (fallback := self.fallback()) is not None:
            first = next(
                (row.start for row in self.history if row.start >= self.activated), end
            )
            right = min(end, first)
            left = max(start, self.activated)
            if left < right and (
                self.latest is None or self.latest.start > self.activated
            ):
                out.append(PriceSlot(left, right, fallback))
        for index, revision in enumerate(self.history):
            left = max(start, revision.start)
            right = min(
                end,
                self.history[index + 1].start if index + 1 < len(self.history) else end,
            )
            if revision.start < self.activated and revision.saved[
                "profile"
            ] != _profile(self.config):
                right = min(right, self.activated)
            if left >= right:
                continue
            if feed:
                out.extend(_clip(revision.feed, left, right))
                continue
            book = revision.book
            slots = _clip(book.slots(left, right), left, right) if book.complete else ()
            if (fallback := revision.saved["profile"].get("fallback")) is not None:
                cursor = left
                for slot in slots:
                    if cursor < slot.start:
                        out.append(PriceSlot(cursor, slot.start, fallback))
                    out.append(slot)
                    cursor = slot.end
                if cursor < right:
                    out.append(PriceSlot(cursor, right, fallback))
            else:
                out.extend(slots)
        return tuple(sorted(out, key=lambda slot: slot.start))

    def feed_price(self, now):
        revision = self.latest
        return (
            next(
                (slot.price for slot in revision.feed if slot.start <= now < slot.end),
                None,
            )
            if revision
            else None
        )

    def status(self, now):
        horizon = now + 3 * DAY
        slots = self._display_slots(now, horizon)
        current = next((slot for slot in slots if slot.start <= now < slot.end), None)
        revision = self.latest
        complete = bool(revision and revision.book.complete)
        change = None
        following = None
        if current:
            change, following = revision.book.next_change(current)
        elif slots:
            change, following = slots[0].start, slots[0].price
        low, high, cheapest, covered = _status_window(slots, now, now + DAY)
        # The 24-hour window selects a price, not the end of the period.
        cheapest_period = []
        if cheapest:
            cheapest_period = [
                revision.book.period_start(cheapest).isoformat(),
                revision.book.next_change(cheapest)[0].isoformat(),
            ]
        local = now.astimezone(ZONE)
        span = revision.book.coverage(local.date()) if revision else None
        state = (
            ("cached" if self.error else "connected")
            if complete and current
            else (
                "fallback"
                if self.fallback() is not None
                else "partial"
                if current
                else "missing"
                if self.last_attempt or self.error
                else "waiting"
            )
        )
        return {
            "state": state,
            "provider": self.catalog_name,
            "error": self.error,
            "last_success": self.last_success.isoformat()
            if self.last_success
            else None,
            "candidate": self.candidate,
            "future_missing": self._future_missing(now),
            "from": span[0].isoformat() if span else None,
            "until": span[1].isoformat() if span else None,
            "price": current.price if current else None,
            "tariff_level": revision.book.tariff_level(now, current.price)
            if current
            else None,
            "fallback": self.fallback(),
            "partial": bool(current and not complete),
            "labels": current.labels if current else (),
            "current_from": revision.book.period_start(current).isoformat()
            if current
            else None,
            "current_until": change.isoformat() if current else None,
            "parts": [part.json() for part in current.parts] if current else [],
            "fixed": revision.book.separate_charges(now) if revision else [],
            "feed_price": self.feed_price(now),
            "min": low,
            "max": high,
            "covered": covered,
            "next": change.isoformat() if change else None,
            "next_price": following,
            "next_level": revision.book.tariff_level(change, following)
            if following is not None
            else None,
            "cheapest": cheapest_period,
            "start": now.isoformat(),
            "slots": _slot_data(_chart_slots(slots, now, horizon)),
        }
