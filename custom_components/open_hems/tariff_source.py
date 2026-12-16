"""Read tariff intervals from a Home Assistant sensor or a JSON endpoint."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .load_management import PriceSlot, price_slots
from .readings import reading

_LOGGER = logging.getLogger(__name__)
_POLL_INTERVAL = timedelta(minutes=5)
TARIFF_SOURCE_AGE = timedelta(minutes=30)
_MAX_RESPONSE_BYTES = 256 * 1024


class TariffSource:
    """Refresh remote prices outside the current-monitoring loop."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, config: dict[str, Any]
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.entity = config.get("price_source")
        self.url = config.get("price_url", "").strip()
        self.last_fetch_failed = False
        self._next_poll: datetime | None = None
        self.last_success: datetime | None = None
        self._slots: tuple[PriceSlot, ...] = ()
        self._cache_key: tuple[str, datetime] | None = None

    def read(self, now: datetime, *, poll: bool = True) -> tuple[PriceSlot, ...]:
        if self.entity:
            state = reading(self.hass, self.entity, now, TARIFF_SOURCE_AGE)
            if state is None or state.state in {"unknown", "unavailable"}:
                return ()
            key = (state.state, state.last_updated)
            if key != self._cache_key:
                self._slots = price_slots(state.attributes.get("prices"))
                self._cache_key = key
            return self._slots

        if poll and self.url and (self._next_poll is None or now >= self._next_poll):
            self._next_poll = now + _POLL_INTERVAL
            self.entry.async_create_background_task(
                self.hass, self._async_fetch(), "Open HEMS tariff API"
            )
        if (
            self.last_success is None
            or not timedelta(0) <= now - self.last_success <= TARIFF_SOURCE_AGE
        ):
            return ()
        return self._slots

    async def _async_fetch(self) -> None:
        try:
            slots = await async_fetch_prices(self.hass, self.url)
        except (ClientError, TimeoutError, ValueError, RecursionError):
            self.last_fetch_failed = True
            _LOGGER.warning(
                "Open HEMS could not read valid price intervals from the configured tariff API"
            )
            return
        self.last_fetch_failed = False
        self._slots = slots
        self.last_success = dt_util.utcnow()


async def async_fetch_prices(hass: HomeAssistant, url: str) -> tuple[PriceSlot, ...]:
    """Read and validate the configured JSON tariff source once."""
    payload = await async_fetch_document(hass, url, limit=_MAX_RESPONSE_BYTES)
    slots = price_slots(payload.get("prices")) if isinstance(payload, dict) else ()
    if not slots:
        raise ValueError("Tariff API returned invalid price intervals")
    return slots


async def async_fetch_document(hass, url, *, limit=2 * 1024 * 1024, session=None, **kwargs):
    """Read bounded JSON using the shared Home Assistant session."""
    if session is None:
        session = async_get_clientsession(hass)
    async with session.get(
        url, timeout=ClientTimeout(total=10), allow_redirects=False, **kwargs
    ) as response:
        if response.status != 200:
            raise ValueError("Tariff API did not return HTTP 200")
        data = bytearray()
        async for chunk in response.content.iter_chunked(16_384):
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Tariff response exceeds maximum size")
        return await hass.async_add_executor_job(json.loads, bytes(data))
