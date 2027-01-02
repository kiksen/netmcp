"""Pure checks of everything an agent sends towards a Cisco device."""

import re
from collections.abc import Sequence
from ipaddress import ip_address

from netmcp.exceptions import GuardError


def _check_line(line: str) -> None:
    """Reject everything which is not a single plain command line."""
    # isprintable() is false for line breaks, tabs, Ctrl-Z and other controls.
    if not line.isprintable() or "?" in line:
        raise GuardError(f"control characters and '?' are not allowed: {line!r}")
    max_line_length = 500
    if len(line) > max_line_length:
        raise GuardError("command line is too long")


def check_show_commands(commands: Sequence[str]) -> None:
    """Raise unless these are 1 to 10 plain show commands.

    Each starts with "show ", has no ">", "?" or control characters and at most
    one output filter: include, exclude, section, begin or count.
    """
    max_commands = 10
    pipe_filters = ("include", "exclude", "section", "begin", "count")
    if not 1 <= len(commands) <= max_commands:
        raise GuardError(f"1 to {max_commands} show commands are allowed")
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
        if not words or words[0] not in pipe_filters:
            raise GuardError(f"after '|' only {', '.join(pipe_filters)}: {command!r}")
        # A further pipe is only a regex "or" if no space surrounds it.
        if re.search(r"\s\||\|\s", rest):
            raise GuardError(f"only one output filter is allowed: {command!r}")


def _is_abbreviation(word: str, keyword: str, minimum: int) -> bool:
    """Tell whether IOS could read the word as the keyword."""
    return len(word) >= minimum and keyword.startswith(word)


def check_config_commands(commands: Sequence[str]) -> None:
    """Raise unless these are 1 to 100 lines which stay in configuration mode.

    Rejected are do, end and exit, also abbreviated or behind "no" or
    "default", as well as empty lines, "?" and control characters. Exec
    commands like reload or write only run through one of these.
    """
    max_lines = 100
    if not 1 <= len(commands) <= max_lines:
        raise GuardError(f"1 to {max_lines} commands are allowed")
    for command in commands:
        _check_line(command)
        words = command.lower().split()
        # IOS reads "no end" and "default end" like "end".
        while words and (words[0] == "no" or _is_abbreviation(words[0], "default", 3)):
            del words[0]
        if not words:
            raise GuardError(f"empty command: {command!r}")
        first = words[0]
        if (
            first == "do"
            or _is_abbreviation(first, "end", 2)
            or _is_abbreviation(first, "exit", 2)
        ):
            raise GuardError(f"command is not allowed: {command!r}")


def check_ping(destination: str, count: int) -> None:
    """Raise unless destination is an IP address and count is 1 to 10.

    netdevices checks the source interface and rejects IPv6 zones.
    """
    try:
        ip_address(destination)
    except ValueError as err:
        raise GuardError(f"not an IP address: {destination!r}") from err
    if not 1 <= count <= 10:
        raise GuardError("count must be 1 to 10")
