"""Tests of the FortiGate reading against a mocked API."""

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from netmcp.cisco import CiscoClient
from netmcp.fortigate import MAX_CHARS, FortiGateClient, FortiGateError, format_reply
from netmcp.guards import GuardError, check_fgt_path
from netmcp.netbox import NetboxResolver
from netmcp.server import create_server


@pytest.mark.parametrize(
    "path",
    [
        "cmdb/firewall/policy",
        "monitor/system/status",
        "log/disk/traffic/forward",
        "cmdb/firewall/address/My Net",
    ],
)
def test_allowed_path(path: str) -> None:
    """The three API trees may be read."""
    assert check_fgt_path(path) == path


@pytest.mark.parametrize(
    "path",
    [
        "monitor/system/config/backup",
        "monitor/system/Config/backup",
        "monitor/system/config",
        "monitor/./system/config/backup",
        "monitor//system/config/backup",
        "cmdb/../logincheck",
        "monitor/system/%63onfig/backup",
        "monitor/system/status?access_token=x",
        "/cmdb/firewall/policy",
        "api/v2/cmdb",
        "",
    ],
)
def test_forbidden_path(path: str) -> None:
    """Blocked and disguised paths are rejected."""
    with pytest.raises(GuardError):
        check_fgt_path(path)


@pytest.mark.parametrize("search", ["AABB.CC00.1122", "aa-bb-cc-00-11-22"])
def test_search_ignores_mac_notation(search: str) -> None:
    """Every notation finds the entry, fields are reduced."""
    payload = {
        "results": [
            {"mac": "aa:bb:cc:00:11:22", "ip": "192.0.2.5"},
            {"mac": "aa:bb:cc:00:11:33", "ip": "192.0.2.6"},
        ]
    }
    text = format_reply(payload, search=search, fields=["ip"], limit=50)
    assert text == 'treffer: 1, gezeigt: 1\n{"ip": "192.0.2.5"}'


def test_limits() -> None:
    """Limit and size cap what is shown, not what is counted."""
    payload = {"results": [{"name": "x" * 1000} for _ in range(100)]}
    text = format_reply(payload, search=None, fields=None, limit=50)
    assert len(text) <= MAX_CHARS + 100
    assert text.startswith("treffer: 100, gezeigt: 19\n")
    assert format_reply(payload, search=None, fields=None, limit=2).startswith(
        "treffer: 100, gezeigt: 2\n"
    )


def test_results_keyed_by_name() -> None:
    """A dictionary of objects counts as several entries."""
    payload = {"results": {"port1": {"name": "port1"}, "port2": {"name": "port2"}}}
    text = format_reply(payload, search="port2", fields=None, limit=50)
    assert text == 'treffer: 1, gezeigt: 1\n{"name": "port2"}'


async def test_request() -> None:
    """HTTPS with the token in the header only."""
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        """Record the request."""
        seen.append(request)
        return httpx2.Response(200, json={"results": []})

    client = FortiGateClient("topsecret", transport=httpx2.MockTransport(handle))
    await client.get("192.0.2.1", "cmdb/firewall/policy", params={"vdom": "root"})
    assert str(seen[0].url) == (
        "https://192.0.2.1/api/v2/cmdb/firewall/policy?vdom=root"
    )
    assert seen[0].headers["Authorization"] == "Bearer topsecret"
    with pytest.raises(GuardError):
        await client.get("192.0.2.1", "cmdb/x", params={"access_token": "y"})


@pytest.mark.parametrize("status", [302, 401])
async def test_errors_hide_token(status: int) -> None:
    """Redirects are not followed and errors never name the token."""
    calls: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        """Answer with a redirect or a denial."""
        calls.append(request)
        return httpx2.Response(status, headers={"Location": "https://192.0.2.99/"})

    client = FortiGateClient("topsecret", transport=httpx2.MockTransport(handle))
    with pytest.raises(FortiGateError) as err:
        await client.get("192.0.2.1", "cmdb/firewall/policy")
    assert "topsecret" not in str(err.value)
    assert len(calls) == 1


async def test_tool(resolver: NetboxResolver, cisco: CiscoClient) -> None:
    """The tool exists with a client, is read-only and checks the path."""
    reply = httpx2.MockTransport(
        lambda request: httpx2.Response(200, json={"results": [{"name": "p1"}]})
    )
    server = create_server(
        resolver, cisco, fortigate=FortiGateClient("t", transport=reply)
    )
    async with Client(server) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
        annotations = tools["fgt_get"].annotations
        assert annotations is not None and annotations.read_only_hint
        result = await client.call_tool(
            "fgt_get", {"device": "lab", "path": "cmdb/firewall/policy"}
        )
        assert result.data == 'treffer: 1, gezeigt: 1\n{"name": "p1"}'
        with pytest.raises(ToolError):
            await client.call_tool(
                "fgt_get", {"device": "lab", "path": "monitor/system/config/x"}
            )
