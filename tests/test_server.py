"""Tests of the tools through an in-memory client."""

import logging
from typing import Any, Literal

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.elicitation import ElicitResult
from fastmcp.exceptions import ToolError
from mcp.shared.exceptions import MCPError

from netmcp.cisco.client import CiscoClient
from netmcp.netbox import NetboxResolver
from netmcp.server import build_server
from tests.conftest import FakeDevice

ERAS = ["legacy", "2026-07-28"]
WRITE = {"device": "lab", "config_lines": ["hostname x"]}


@pytest.fixture
def server(resolver: NetboxResolver, cisco: CiscoClient) -> FastMCP:
    """The server with fakes behind it."""
    return build_server(resolver, cisco, debug=True)


async def test_tools_and_annotations(server: FastMCP) -> None:
    """Four tools, one of them destructive."""
    async with Client(server) as client:
        tools = {tool.name: tool.annotations for tool in await client.list_tools()}
    assert set(tools) == {
        "cisco_show",
        "cisco_ping",
        "convert_mac",
        "cisco_apply_config",
    }
    write = tools.pop("cisco_apply_config")
    assert write is not None
    assert write.destructive_hint
    assert all(a is not None and a.read_only_hint for a in tools.values())


async def test_read_tools(server: FastMCP, device: FakeDevice) -> None:
    """Read tools work without any question."""
    async with Client(server) as client:
        shown = await client.call_tool(
            "cisco_show", {"device": "lab", "commands": ["show clock"]}
        )
        await client.call_tool(
            "cisco_ping", {"device": "lab", "destination": "192.0.2.9"}
        )
    assert "show clock" in shown.data
    assert "ping 192.0.2.9 None 5" in device.calls


async def test_forbidden_input_never_connects(
    server: FastMCP, device: FakeDevice
) -> None:
    """The check comes before the connection."""
    async with Client(server) as client:
        with pytest.raises(ToolError):
            await client.call_tool(
                "cisco_apply_config", {"device": "lab", "config_lines": ["do reload"]}
            )
    assert device.calls == []


async def test_rejected_ping_part_is_a_tool_error(
    server: FastMCP, device: FakeDevice
) -> None:
    """The input check of netdevices reaches the agent."""
    device.errors["ping"] = ValueError("not an interface name")
    async with Client(server) as client:
        with pytest.raises(ToolError, match="not an interface name"):
            await client.call_tool(
                "cisco_ping", {"device": "lab", "destination": "192.0.2.9"}
            )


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
        await client.call_tool("cisco_apply_config", WRITE)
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
            await client.call_tool("cisco_apply_config", WRITE)
    assert device.calls == []


async def test_rejected_input_logs_no_traceback(
    server: FastMCP, caplog: pytest.LogCaptureFixture
) -> None:
    """An expected refusal is one log line and reaches the agent unchanged."""
    fastmcp_logger = logging.getLogger("fastmcp")
    fastmcp_logger.addHandler(caplog.handler)
    try:
        async with Client(server) as client:
            with pytest.raises(ToolError, match="^command must start with"):
                await client.call_tool(
                    "cisco_show", {"device": "lab", "commands": ["reload"]}
                )
    finally:
        fastmcp_logger.removeHandler(caplog.handler)
    records = [r for r in caplog.records if r.name.startswith("fastmcp")]
    assert records
    assert not any(record.exc_info for record in records)


async def test_config_lines_are_stripped(server: FastMCP, device: FakeDevice) -> None:
    """Indentation is removed after the check, the order stays."""

    async def approve(
        message: str, response_type: Any, params: Any, context: Any
    ) -> ElicitResult[Any]:
        """Approve."""
        name = next(iter(response_type.__dataclass_fields__))
        return ElicitResult(
            action="accept", content=response_type(**{name: "ausführen"})
        )

    lines = ["interface Loopback1", " description x "]
    async with Client(server, elicitation_handler=approve) as client:
        await client.call_tool(
            "cisco_apply_config", {"device": "lab", "config_lines": lines}
        )
    assert "apply 2 'interface Loopback1\\ndescription x'" in device.calls
