"""Tests for the debug logging of failed tool calls."""

import logging

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from netmcp.middleware import DebugLog


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ToolError("no primary IPv4"), "ToolError: no primary IPv4"),
        (RuntimeError("boom"), "RuntimeError: boom"),
    ],
)
async def test_log_failed_call_in_one_line(
    caplog: pytest.LogCaptureFixture, error: Exception, expected: str
) -> None:
    """A failed call is logged with type and text, without a traceback."""
    server = FastMCP("test")
    server.add_middleware(DebugLog())

    @server.tool()
    def fail() -> str:
        """Raise the error of this case."""
        raise error

    caplog.set_level(logging.DEBUG, logger="netmcp.middleware")
    async with Client(server) as client:
        with pytest.raises(ToolError):
            await client.call_tool("fail")

    records = [
        record
        for record in caplog.records
        if record.name == "netmcp.middleware" and "failed" in record.getMessage()
    ]
    assert len(records) == 1
    assert records[0].getMessage() == f"call fail failed: {expected}"
    assert records[0].exc_info is None
