"""Start the server from the command line."""

import logging
import os
import sys

from fastmcp import FastMCP
from pydantic import ValidationError

from netmcp.cisco import tools as cisco_tools
from netmcp.cisco.client import CiscoClient
from netmcp.config import Settings
from netmcp.fortigate import tools as fortigate_tools
from netmcp.fortigate.client import FortiGateClient
from netmcp.mac import mac as mac_tools
from netmcp.middleware import DebugLog
from netmcp.netbox import NetboxResolver


def _set_up_logging(settings: Settings) -> None:
    """Log to stderr or a file, never to stdout, which belongs to the protocol."""
    handler: logging.Handler = logging.StreamHandler(sys.stderr)
    if settings.mcp_log_dir is not None:
        # The files may contain configurations with hashes and communities.
        settings.mcp_log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = settings.mcp_log_dir / "netmcp.log"
        path.touch(mode=0o600)
        handler = logging.FileHandler(path)
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
    )
    # Only this package gets verbose, libraries might log credentials.
    logging.getLogger("netmcp").setLevel(
        logging.DEBUG if settings.mcp_debug else logging.INFO
    )


def load_settings() -> Settings:
    try:
        settings = Settings()
    except ValidationError as err:
        sys.exit(f"netmcp: {err}")

    return settings


app = FastMCP("netmcp")  # , mask_error_details=False)


def create_server() -> FastMCP:

    settings = load_settings()
    os.environ["REQUEST_STATE_KEY"] = settings.request_state_key.get_secret_value()

    # The agent needs the error texts, so they must not be masked.

    _set_up_logging(settings)

    netbox_resolver = NetboxResolver(
        settings.netbox_url, settings.netbox_token.get_secret_value()
    )

    cisco_client = CiscoClient(settings)

    if settings.forti_token is not None:
        fortigate_clinet = FortiGateClient(
            settings.forti_token.get_secret_value(),
            verify_tls=settings.forti_verify_tls,
        )
        fortigate_tools.register(app, netbox_resolver, fortigate_clinet)

    if settings.mcp_debug:
        app.add_middleware(DebugLog())

    cisco_tools.register(app, netbox_resolver, cisco_client, settings)
    mac_tools.register(app)
    return app


app = create_server()


def main():
    pass


if __name__ == "__main__":
    settings = load_settings()
    print(settings)
    app.run(
        show_banner=False,
        transport=settings.transport,
        port=settings.port,
        host=settings.host,
    )
