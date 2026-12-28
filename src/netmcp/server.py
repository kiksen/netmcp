"""Put the FastMCP server together."""

from fastmcp import FastMCP

from netmcp import mac
from netmcp.cisco import tools as cisco_tools
from netmcp.cisco.client import CiscoClient
from netmcp.fortigate import tools as fortigate_tools
from netmcp.fortigate.client import FortiGateClient
from netmcp.middleware import DebugLog
from netmcp.netbox import NetboxResolver


def create_server(
    resolver: NetboxResolver,
    cisco: CiscoClient,
    *,
    fortigate: FortiGateClient | None = None,
    debug: bool = False,
) -> FastMCP:
    """Build the server, the FortiGate tool only exists with a client for it."""
    # The agent needs the error texts, so they must not be masked.
    server: FastMCP = FastMCP("netmcp", mask_error_details=False)
    if debug:
        server.add_middleware(DebugLog())
    cisco_tools.register(server, resolver, cisco)
    mac.register(server)
    if fortigate is not None:
        fortigate_tools.register(server, resolver, fortigate)
    return server
