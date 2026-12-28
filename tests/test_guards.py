"""Tests of the input checks."""

import pytest

from netmcp.guards import (
    GuardError,
    check_config_commands,
    check_ping,
    check_show_commands,
    mac_formats,
)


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
    assert check_show_commands([command]) == [command]


@pytest.mark.parametrize(
    "command",
    [
        "sh version",
        "reload",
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
        "end",
        "en",
        "exit",
        "archive",
        "no archive",
        "default archive",
        "arch",
        "banner motd #",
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
    """Normal lines pass and are stripped."""
    lines = ["interface Loopback99", " no shutdown", "exit-address-family"]
    assert check_config_commands(lines) == [line.strip() for line in lines]


def test_allowed_ping() -> None:
    """Addresses of both families pass."""
    check_ping("192.0.2.1", 1)
    check_ping("2001:db8::1", 10)


@pytest.mark.parametrize(("ip", "count"), [("host", 5), ("192.0.2.1", 11)])
def test_bad_ping(ip: str, count: int) -> None:
    """Names and long runs are rejected."""
    with pytest.raises(GuardError):
        check_ping(ip, count)


@pytest.mark.parametrize("mac", ["AA:BB:CC:00:11:22", "aabb.cc00.1122"])
def test_mac(mac: str) -> None:
    """Both notations come out."""
    result = mac_formats(mac)
    assert result.cisco == "aabb.cc00.1122"
    assert result.fortigate == "aa:bb:cc:00:11:22"


def test_bad_mac() -> None:
    """Not a MAC."""
    with pytest.raises(GuardError):
        mac_formats("aabb")
