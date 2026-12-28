"""Configuration and secrets, read from the environment only."""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ShowTransport(StrEnum):
    """How the show commands reach a device."""

    SSH = "ssh"
    NETCONF_CLI = "netconf-cli"


class Settings(BaseSettings):
    """Each field is read from the environment variable of the same name."""

    model_config = SettingsConfigDict(
        frozen=True,
        env_ignore_empty=True,
        # Start errors must not repeat what was given.
        hide_input_in_errors=True,
    )

    netbox_url: str = Field(min_length=1)
    netbox_token: SecretStr
    cisco_user: str = Field(min_length=1)
    cisco_pass: SecretStr
    cisco_show_transport: ShowTransport = ShowTransport.SSH
    # Without a token there is no FortiGate tool.
    fgt_token: SecretStr | None = None
    fgt_verify_tls: bool = False
    mcp_debug: bool = False
    mcp_log_dir: Path | None = None
