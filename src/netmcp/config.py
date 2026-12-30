"""Configuration and secrets, read from the environment only."""

import sys
from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Path to the .env file, independent of the working directory.
# Adjust parents[...] to your layout: 0 = same folder as this file.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

print(f"Loading Env from {ENV_FILE}", file=sys.stderr)


class ShowTransport(StrEnum):
    """How the show commands reach a device."""

    SSH = "ssh"
    NETCONF_CLI = "netconf-cli"


class Settings(BaseSettings):
    """Each field is read from the environment variable of the same name."""

    model_config = SettingsConfigDict(
        frozen=True,
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        # The .env may hold variables that are not fields here.
        extra="ignore",
        # Start errors must not repeat what was given.
        hide_input_in_errors=True,
    )
    transport: str
    host: str
    port: int

    netbox_url: str = Field(min_length=1)
    netbox_token: SecretStr
    cisco_user: str = Field(min_length=1)
    cisco_pass: SecretStr
    cisco_show_transport: ShowTransport = ShowTransport.SSH
    # Without a token there is no FortiGate tool.
    forti_token: SecretStr | None = None
    forti_verify_tls: bool = False
    mcp_debug: bool = False
    mcp_log_dir: Path | None = None

    # for elicitation
    request_state_key: SecretStr
