"""Resolve NetBox device names to their primary IPv4 address."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from ipaddress import IPv4Interface
from typing import Any, Final

import httpx2
from fastmcp.exceptions import ToolError

CACHE_SECONDS: Final = 600.0


class DeviceLookupError(ToolError):
    """A device name cannot be turned into a management address."""


@dataclass(frozen=True, slots=True)
class DeviceTarget:
    """A device which may be connected to."""

    name: str
    host: str
    platform: str | None
    role: str | None


def _read_slug(device: dict[str, Any], field: str) -> str | None:
    """Return the slug of a nested object of a device, None if it is not set."""
    nested = device.get(field)
    return nested["slug"] if nested else None


class NetboxResolver:
    """Look up devices in NetBox and cache the answers."""

    def __init__(
        self,
        url: str,
        token: str,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Store the NetBox access, transport and clock are meant for tests."""
        self._url: str = url.rstrip("/")
        # NetBox v2 tokens are sent as bearer tokens, v1 tokens are not.
        scheme = "Bearer" if token.startswith("nbt_") else "Token"
        self._headers: dict[str, str] = {"Authorization": f"{scheme} {token}"}
        self._transport: httpx2.AsyncBaseTransport | None = transport
        self._clock: Callable[[], float] = clock
        self._cache: dict[str, tuple[float, DeviceTarget]] = {}

    async def resolve(self, name: str) -> DeviceTarget:
        """Return the only device of this name which has a primary IPv4."""
        key = name.strip().lower()
        if not key:
            raise DeviceLookupError("the device name is empty")
        cached = self._cache.get(key)
        if cached is not None and self._clock() - cached[0] < CACHE_SECONDS:
            return cached[1]
        target = await self._fetch_device(key)
        self._cache[key] = (self._clock(), target)
        return target

    async def _fetch_device(self, name: str) -> DeviceTarget:
        """Fetch the one device of this name with a primary IPv4 from NetBox."""
        try:
            async with httpx2.AsyncClient(
                headers=self._headers, transport=self._transport, timeout=15
            ) as client:
                response = await client.get(
                    f"{self._url}/api/dcim/devices/", params={"name__ie": name}
                )
                response.raise_for_status()
            devices = response.json()["results"]
        except (httpx2.HTTPError, ValueError, KeyError) as err:
            raise DeviceLookupError(f"NetBox request failed: {err}") from err
        if len(devices) != 1:
            raise DeviceLookupError(
                f"NetBox knows {len(devices)} devices named {name!r}, expected one"
            )
        device = devices[0]
        primary = device.get("primary_ip4")
        if not primary:
            raise DeviceLookupError(f"device {name!r} has no primary IPv4 in NetBox")
        host = str(IPv4Interface(primary["address"]).ip)
        return DeviceTarget(
            device["name"],
            host,
            platform=_read_slug(device, "platform"),
            role=_read_slug(device, "role"),
        )
