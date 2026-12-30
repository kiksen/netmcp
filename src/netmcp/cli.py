"""Start the server from the command line."""

import logging
import sys

from pydantic import ValidationError

from netmcp.cisco.client import CiscoClient
from netmcp.config import Settings
from netmcp.fortigate.client import FortiGateClient
from netmcp.netbox import NetboxResolver
from netmcp.server import build_server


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


def main() -> None:
    """Start the server over stdio."""
    try:
        settings = Settings()
    except ValidationError as err:
        sys.exit(f"netmcp: {err}")
    _set_up_logging(settings)
    server = build_server(
        NetboxResolver(settings.netbox_url, settings.netbox_token.get_secret_value()),
        CiscoClient(settings),
        fortigate=(
            FortiGateClient(
                settings.fgt_token.get_secret_value(),
                verify_tls=settings.fgt_verify_tls,
            )
            if settings.fgt_token
            else None
        ),
        debug=settings.mcp_debug,
    )
    server.run(show_banner=False, transport=settings.transport)
