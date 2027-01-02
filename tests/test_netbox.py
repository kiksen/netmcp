"""Tests of the NetBox lookup."""

import httpx2
import pytest

from netmcp.netbox import CACHE_SECONDS, DeviceLookupError, NetboxResolver
from tests.conftest import netbox_handler

LAB: dict[str, object] = {"name": "Lab", "primary_ip4": {"address": "192.0.2.1/24"}}


async def test_resolves_and_caches() -> None:
    """The answer is reused until it expires."""
    requests: list[httpx2.Request] = []
    now = [0.0]

    def handle(request: httpx2.Request) -> httpx2.Response:
        """Count the requests."""
        requests.append(request)
        return netbox_handler([LAB])(request)

    resolver = NetboxResolver(
        "http://netbox/",
        "nbt_abc",
        transport=httpx2.MockTransport(handle),
        clock=lambda: now[0],
    )
    assert (await resolver.resolve("lab")).host == "192.0.2.1"
    await resolver.resolve("LAB")
    assert len(requests) == 1
    assert requests[0].headers["Authorization"] == "Bearer nbt_abc"
    now[0] = CACHE_SECONDS + 1
    await resolver.resolve("lab")
    assert len(requests) == 2


@pytest.mark.parametrize(
    "results", [[], [LAB, LAB], [{"name": "lab", "primary_ip4": None}]]
)
async def test_rejects_unclear_devices(results: list[dict[str, object]]) -> None:
    """Only one hit with a primary address counts."""
    transport = httpx2.MockTransport(netbox_handler(results))
    resolver = NetboxResolver("http://netbox", "t", transport=transport)
    with pytest.raises(DeviceLookupError):
        await resolver.resolve("lab")


@pytest.mark.parametrize(
    ("nested", "expected"),
    [
        ({"platform": {"slug": "ios-xe"}, "role": {"slug": "access"}}, "ios-xe"),
        ({"platform": None, "role": {"slug": "access"}}, None),
    ],
)
async def test_reads_platform_and_role(
    nested: dict[str, object], expected: str | None
) -> None:
    """The slugs come from the device object, a missing platform is None."""
    transport = httpx2.MockTransport(netbox_handler([LAB | nested]))
    resolver = NetboxResolver("http://netbox", "t", transport=transport)
    target = await resolver.resolve("lab")
    assert (target.platform, target.role) == (expected, "access")


async def test_http_error_hides_token() -> None:
    """Errors never name the token."""
    transport = httpx2.MockTransport(lambda request: httpx2.Response(403))
    resolver = NetboxResolver("http://netbox", "topsecret", transport=transport)
    with pytest.raises(DeviceLookupError) as err:
        await resolver.resolve("lab")
    assert "topsecret" not in str(err.value)
