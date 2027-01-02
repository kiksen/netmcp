"""Tests of the Cisco input checks."""

import pytest

from netmcp.cisco.guards import (
    check_config_commands,
    check_ping,
    check_show_commands,
)
from netmcp.exceptions import GuardError


@pytest.mark.parametrize(
    "command",
    [
        "show version",
        "show run | include ^interface",
        "show run | section router|line",
        "show log | count Down",
    ],
)
def test_allowed_show(command: str) -> None:
    """Harmless show commands pass."""
    check_show_commands([command])


@pytest.mark.parametrize(
    "command",
    [
        "sh version",
        "reload",
        "write",
        "wr",
        "write erase",
        "show run\nreload",
        "show run\x1a",
        "show run > flash:x",
        "show ?",
        "show run | redirect flash:x",
        "show run | inc x",
        "show run | include a | redirect flash:x",
        "show run | include a |tee flash:x",
        "show run |",
    ],
)
def test_forbidden_show(command: str) -> None:
    """Everything else is rejected, also together with a good command."""
    with pytest.raises(GuardError):
        check_show_commands(["show version", command])


def test_show_count() -> None:
    """1 to 10 commands."""
    for commands in ([], ["show clock"] * 11):
        with pytest.raises(GuardError):
            check_show_commands(commands)


@pytest.mark.parametrize(
    "command",
    [
        "do reload",
        "do write",
        "end",
        "en",
        "exit",
        "ex",
        "no end",
        "default end",
        "def exit",
        "description a\nend",
        "ip route ?",
        "",
        "no",
    ],
)
def test_forbidden_config(command: str) -> None:
    """Commands which escape the guard rails are rejected."""
    with pytest.raises(GuardError):
        check_config_commands([command])


def test_allowed_config() -> None:
    """Normal lines pass."""
    check_config_commands(
        [
            "interface Loopback99",
            " no shutdown",
            "exit-address-family",
            "wrr-queue cos-map 1 1",
        ]
    )


def test_allowed_ping() -> None:
    """Addresses of both families pass."""
    check_ping("192.0.2.1", 1)
    check_ping("2001:db8::1", 10)


@pytest.mark.parametrize(("destination", "count"), [("host", 5), ("192.0.2.1", 11)])
def test_bad_ping(destination: str, count: int) -> None:
    """Names and long runs are rejected."""
    with pytest.raises(GuardError):
        check_ping(destination, count)
