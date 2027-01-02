"""Tests of the FortiGate reading against a mocked API."""

import httpx2
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from netmcp.cisco.client import CiscoClient
from netmcp.exceptions import GuardError
from netmcp.fortigate.client import FortiGateClient, FortiGateError
from netmcp.netbox import NetboxResolver
from netmcp.server import build_server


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
    paths: list[str] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        """Record the path."""
        paths.append(request.url.path)
        return httpx2.Response(200, json={"results": [{"name": "p1"}]})

    reply = httpx2.MockTransport(handle)
    server = build_server(
        resolver, cisco, fortigate=FortiGateClient("t", transport=reply)
    )
    async with Client(server) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
        annotations = tools["fortigate_get"].annotations
        assert annotations is not None and annotations.read_only_hint
        result = await client.call_tool(
            "fortigate_get", {"device": "lab", "path": "cmdb/firewall/policy/"}
        )
        assert result.data == 'treffer: 1, gezeigt: 1\n{"name": "p1"}'
        assert paths == ["/api/v2/cmdb/firewall/policy"]
        with pytest.raises(ToolError):
            await client.call_tool(
                "fortigate_get", {"device": "lab", "path": "monitor/system/config/x"}
            )
