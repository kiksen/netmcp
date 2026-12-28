"""MAC address notations."""

import re
from dataclasses import dataclass

from fastmcp import FastMCP
from mcp_types import ToolAnnotations

from netmcp.errors import GuardError


@dataclass(frozen=True, slots=True)
class MacFormats:
    """One MAC address in the two common notations."""

    cisco: str
    fortigate: str


def mac_formats(mac: str) -> MacFormats:
    """Convert a MAC address in any usual notation."""
    digits = re.sub(r"[.:\- ]", "", mac).lower()
    if not re.fullmatch(r"[0-9a-f]{12}", digits):
        raise GuardError(f"not a MAC address: {mac!r}")
    return MacFormats(
        cisco=".".join(digits[i : i + 4] for i in range(0, 12, 4)),
        fortigate=":".join(digits[i : i + 2] for i in range(0, 12, 2)),
    )


def register(server: FastMCP) -> None:
    """Add the MAC conversion tool."""

    @server.tool(name="mac_formats", annotations=ToolAnnotations(read_only_hint=True))
    def mac_formats_tool(mac: str) -> dict[str, str]:
        """Convert a MAC address into the Cisco and FortiGate notations."""
        formats = mac_formats(mac)
        return {"cisco": formats.cisco, "fortigate": formats.fortigate}
