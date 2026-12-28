"""Tests of the tools through an in-memory client."""

from typing import Any, Literal

import pytest
from conftest import FakeDevice
from fastmcp import Client, FastMCP
from fastmcp.client.elicitation import ElicitResult
from fastmcp.exceptions import ToolError
from mcp.shared.exceptions import MCPError

from netmcp.cisco import CiscoClient
from netmcp.netbox import NetboxResolver
from netmcp.server import create_server

ERAS = ["legacy", "2026-07-28"]
WRITE = {"device": "lab", "commands": ["hostname x"]}


@pytest.fixture
def server(resolver: NetboxResolver, cisco: CiscoClient) -> FastMCP:
    """The server with fakes behind it."""
    return create_server(resolver, cisco, debug=True)


async def test_tools_and_annotations(server: FastMCP) -> None:
    """Four tools, one of them destructive."""
    async with Client(server) as client:
        tools = {tool.name: tool.annotations for tool in await client.list_tools()}
    assert set(tools) == {"cisco_show", "cisco_ping", "mac_formats", "cisco_cli_write"}
    write = tools.pop("cisco_cli_write")
    assert write is not None
    assert write.destructive_hint
    assert all(a is not None and a.read_only_hint for a in tools.values())


async def test_read_tools(server: FastMCP, device: FakeDevice) -> None:
    """Read tools work without any question."""
    async with Client(server) as client:
        shown = await client.call_tool(
            "cisco_show", {"device": "lab", "commands": ["show clock"]}
        )
        await client.call_tool("cisco_ping", {"device": "lab", "ip": "192.0.2.9"})
    assert "show clock" in shown.data
    assert "ping 192.0.2.9 None 5" in device.calls


async def test_forbidden_input_never_connects(
    server: FastMCP, device: FakeDevice
) -> None:
    """The check comes before the connection."""
    async with Client(server) as client:
        with pytest.raises(ToolError):
            await client.call_tool(
                "cisco_cli_write", {"device": "lab", "commands": ["do reload"]}
            )
    assert device.calls == []


async def test_rejected_ping_part_is_a_tool_error(
    server: FastMCP, device: FakeDevice
) -> None:
    """The input check of netdevices reaches the agent."""
    device.errors["ping"] = ValueError("not an interface name")
    async with Client(server) as client:
        with pytest.raises(ToolError, match="not an interface name"):
            await client.call_tool("cisco_ping", {"device": "lab", "ip": "192.0.2.9"})


@pytest.mark.parametrize("era", ERAS)
@pytest.mark.parametrize(
    ("action", "choice", "written"),
    [
        ("accept", "ausführen", True),
        ("accept", "abbrechen", False),
        ("decline", None, False),
        ("cancel", None, False),
    ],
)
async def test_elicitation(
    server: FastMCP,
    device: FakeDevice,
    era: str,
    action: Literal["accept", "decline", "cancel"],
    choice: str | None,
    written: bool,
) -> None:
    """Only the explicit choice writes, in both protocol eras."""
    questions: list[str] = []
    titles: list[str] = []

    async def answer(
        message: str, response_type: Any, params: Any, context: Any
    ) -> ElicitResult[Any]:
        """Answer as the user."""
        questions.append(message)
        (field,) = params.requested_schema["properties"].values()
        titles.append(field["title"])
        content = (
            None
            if choice is None
            else response_type(
                **{next(iter(response_type.__dataclass_fields__)): choice}
            )
        )
        return ElicitResult(action=action, content=content)

    async with Client(server, mode=era, elicitation_handler=answer) as client:
        await client.call_tool("cisco_cli_write", WRITE)
    assert any(c.startswith("apply") for c in device.calls) is written
    assert questions == ["hostname x"]
    assert titles == ["lab 192.0.2.1, Rollback 2 min"]


@pytest.mark.parametrize("era", ERAS)
async def test_without_elicitation_nothing_is_written(
    server: FastMCP, device: FakeDevice, era: str
) -> None:
    """A client which cannot ask cannot write."""
    async with Client(server, mode=era) as client:
        with pytest.raises((ToolError, MCPError)):
            await client.call_tool("cisco_cli_write", WRITE)
    assert device.calls == []
