"""Show, ping and guarded configuration of Cisco devices."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Final

from netdevices.exceptions import NetdeviceError
from netdevices.models.change import ChangeResult, ChangeStatus
from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.ssh_cli_session import SshCliSession

from netmcp.config import Settings, ShowTransport
from netmcp.netconf import LegacyNetconfSession

logger = logging.getLogger(__name__)

MAX_OUTPUT: Final = 8000
REVERT_MINUTES: Final = 2
_AFTER_TIMER: Final = f"nach {REVERT_MINUTES} Minuten"
# What the agent is told about each outcome: headline and advice.
_OUTCOMES: Final = {
    ChangeStatus.CONFIRMED: (
        "OK",
        "Änderung bestätigt. Sie ist nicht in der startup-config gespeichert.",
    ),
    ChangeStatus.ABORTED: ("ABGEBROCHEN, nichts geändert", ""),
    ChangeStatus.ROLLED_BACK: ("ZURÜCKGEROLLT", ""),
    ChangeStatus.ROLLBACK_PENDING: (
        "NICHT BESTÄTIGT, Rollback durch Timer",
        f"Das Gerät rollt {_AFTER_TIMER} selbst zurück. Lesend prüfen.",
    ),
    ChangeStatus.UNKNOWN: (
        "STATUS UNBEKANNT",
        (
            "Nicht erneut schreiben. Unbestätigte Änderungen rollt das Gerät "
            f"{_AFTER_TIMER} zurück, danach lesend prüfen."
        ),
    ),
}

type DeviceFactory = Callable[[str, Settings], CiscoIOS]


def _ssh_device(ip: str, settings: Settings) -> CiscoIOS:
    """Create a device reached over SSH."""
    password = settings.cisco_pass.get_secret_value()
    return CiscoIOS(SshCliSession(ip, settings.cisco_user, password))


def _netconf_device(ip: str, settings: Settings) -> CiscoIOS:
    """Create a device reached over the legacy NETCONF CLI agent."""
    password = settings.cisco_pass.get_secret_value()
    session = LegacyNetconfSession(ip, settings.cisco_user, password, port=22)
    return CiscoIOS(session)


def _shorten(text: str) -> str:
    """Cut long device output and say so."""
    if len(text) <= MAX_OUTPUT:
        return text
    return f"{text[:MAX_OUTPUT]}\n[gekürzt: {len(text)} Zeichen insgesamt]"


def describe(result: ChangeResult) -> str:
    """Format the outcome of a change for the agent."""
    headline, advice = _OUTCOMES[result.status]
    text = " ".join(part for part in (result.detail, advice) if part)
    return f"{headline}: {text}"


class CiscoClient:
    """Run the operations of the tools on a device given by its address."""

    def __init__(
        self,
        settings: Settings,
        *,
        cli_factory: DeviceFactory = _ssh_device,
        show_factory: DeviceFactory | None = None,
    ) -> None:
        """Store the settings, the factories are replaced in tests."""
        self._settings: Settings = settings
        self._cli_factory: DeviceFactory = cli_factory
        if show_factory is None:
            show_factory = (
                _netconf_device
                if settings.cisco_transport is ShowTransport.NETCONF_CLI
                else _ssh_device
            )
        self._show_factory: DeviceFactory = show_factory
        # Only valid within one process.
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._writes: set[asyncio.Task[ChangeResult]] = set()

    async def show(self, ip: str, commands: Sequence[str]) -> str:
        """Run checked show commands in one session."""
        async with self._show_factory(ip, self._settings) as device:
            results = await device.show(commands)
        blocks = []
        for command, result in results.items():
            logger.debug("output of %r on %s:\n%s", command, ip, result.data)
            mark = " (vom Gerät abgelehnt)" if result.failed else ""
            blocks.append(f"### {command}{mark}\n{_shorten(result.data)}")
        return "\n\n".join(blocks)

    async def ping(
        self, ip: str, target: str, source_interface: str | None, count: int
    ) -> str:
        """Ping target from the device."""
        async with self._cli_factory(ip, self._settings) as device:
            output = await device.ping(target, source_interface, count)
        logger.debug("ping of %s from %s:\n%s", target, ip, output)
        return _shorten(output)

    async def write(self, ip: str, commands: Sequence[str]) -> ChangeResult:
        """Apply approved commands, unconfirmed changes are rolled back.

        The change runs in its own task: if the client cancels the call, the
        task goes on and keeps the device locked until it is done.
        """
        task = asyncio.create_task(self._locked_write(ip, commands))
        self._writes.add(task)
        task.add_done_callback(self._writes.discard)
        return await asyncio.shield(task)

    async def _locked_write(self, ip: str, commands: Sequence[str]) -> ChangeResult:
        """Run one change at a time per device and log its outcome."""
        async with self._locks[ip]:
            result = await self._write(ip, commands)
        logger.info("write on %s: %r -> %s", ip, list(commands), describe(result))
        return result

    async def _write(self, ip: str, commands: Sequence[str]) -> ChangeResult:
        """Change under a revert timer, netdevices confirms or rolls back."""
        try:
            async with self._cli_factory(ip, self._settings) as device:
                return await device.apply_confirmed("\n".join(commands), REVERT_MINUTES)
        except NetdeviceError as err:
            # Only opening raises, apply_confirmed reports failures in its result.
            return ChangeResult(ChangeStatus.ABORTED, str(err))
