"""Pure checks of everything an agent sends towards a Cisco device."""

import re
from collections.abc import Sequence
from ipaddress import ip_address
from typing import Final

from netmcp.errors import GuardError

MAX_SHOW_COMMANDS: Final = 10
MAX_CONFIG_COMMANDS: Final = 100
MAX_LINE_LENGTH: Final = 500
_PIPE_FILTERS: Final = ("include", "exclude", "section", "begin", "count")


def _check_line(line: str) -> None:
    """Reject everything which is not a single plain command line."""
    # isprintable() is false for line breaks, tabs, Ctrl-Z and other controls.
    if not line.isprintable() or "?" in line:
        raise GuardError(f"control characters and '?' are not allowed: {line!r}")
    if len(line) > MAX_LINE_LENGTH:
        raise GuardError("command line is too long")


def check_show_commands(commands: Sequence[str]) -> list[str]:
    """Return the commands if every one of them is a harmless show command."""
    if not 1 <= len(commands) <= MAX_SHOW_COMMANDS:
        raise GuardError(f"1 to {MAX_SHOW_COMMANDS} show commands are allowed")
    for command in commands:
        _check_line(command)
        if not command.startswith("show "):
            raise GuardError(f"command must start with 'show ': {command!r}")
        if ">" in command:
            raise GuardError(f"'>' is not allowed: {command!r}")
        _, pipe, rest = command.partition("|")
        if not pipe:
            continue
        words = rest.split()
        if not words or words[0] not in _PIPE_FILTERS:
            raise GuardError(f"after '|' only {', '.join(_PIPE_FILTERS)}: {command!r}")
        # A further pipe is only a regex "or" if no space surrounds it.
        if re.search(r"\s\||\|\s", rest):
            raise GuardError(f"only one output filter is allowed: {command!r}")
    return list(commands)


def _abbreviates(word: str, keyword: str, minimum: int) -> bool:
    """Tell whether IOS could read the word as the keyword."""
    return len(word) >= minimum and keyword.startswith(word)


def check_config_commands(commands: Sequence[str]) -> list[str]:
    """Return the stripped configuration lines if none of them is forbidden."""
    if not 1 <= len(commands) <= MAX_CONFIG_COMMANDS:
        raise GuardError(f"1 to {MAX_CONFIG_COMMANDS} commands are allowed")
    lines = []
    for command in commands:
        _check_line(command)
        words = command.lower().split()
        while words and (words[0] == "no" or _abbreviates(words[0], "default", 3)):
            del words[0]
        if not words:
            raise GuardError(f"empty command: {command!r}")
        first = words[0]
        # "end" and "exit" could leave the configuration mode, so that the
        # following lines would run as exec commands.
        if (
            first == "do"
            or _abbreviates(first, "end", 2)
            or _abbreviates(first, "exit", 2)
            or _abbreviates(first, "archive", 3)
            or _abbreviates(first, "banner", 3)
        ):
            raise GuardError(f"command is not allowed: {command!r}")
        lines.append(command.strip())
    return lines


def check_ping(ip: str, count: int) -> None:
    """Limit a ping, netdevices checks the syntax of its parts."""
    try:
        ip_address(ip)
    except ValueError as err:
        raise GuardError(f"not an IP address: {ip!r}") from err
    if not 1 <= count <= 10:
        raise GuardError("count must be 1 to 10")
