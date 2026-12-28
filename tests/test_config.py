"""Tests of the configuration."""

import pytest
from pydantic import ValidationError

from netmcp.config import Settings, ShowTransport

ENV = {
    "NETBOX_URL": "http://netbox",
    "NETBOX_TOKEN": "nbtoken",
    "CISCO_USER": "user",
    "CISCO_PASS": "pw-secret",
}


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the required variables."""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)


def test_defaults_and_hidden_secrets() -> None:
    """SSH without TLS check is the default and secrets are not printed."""
    settings = Settings()
    assert settings.cisco_show_transport is ShowTransport.SSH
    assert not settings.mcp_debug
    assert not settings.fgt_verify_tls
    assert settings.fgt_token is None
    assert "pw-secret" not in repr(settings)
    assert "nbtoken" not in repr(settings)


@pytest.mark.parametrize("name", list(ENV))
def test_missing_value_stops_start(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every one of these values is required, empty counts as missing."""
    monkeypatch.setenv(name, "")
    with pytest.raises(ValidationError, match=name.lower()):
        Settings()


@pytest.mark.parametrize(
    ("name", "value"), [("CISCO_SHOW_TRANSPORT", "yang"), ("FGT_VERIFY_TLS", "ture")]
)
def test_typo_stops_start(
    name: str, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unknown values are errors, which do not repeat the input."""
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as err:
        Settings()
    assert value not in str(err.value)
