"""Show, ping and guarded configuration of Cisco devices."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Final

from netdevices.exceptions import NetdeviceError
from netdevices.models.change import ChangeResult, ChangeStatus
from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.ssh_cli_session import SshCliSession

from netmcp.config import Settings, ShowTransport

logger = logging.getLogger(__name__)
REVERT_MINUTES: Final = 2
type DeviceFactory = Callable[[str, Settings, ShowTransport], CiscoIOS]


def _build_device(host: str, settings: Settings, transport: ShowTransport) -> CiscoIOS:
    """Create a device reached over the given transport."""
    user = settings.cisco_user
    password = settings.cisco_pass.get_secret_value()
    if transport is ShowTransport.NETCONF_CLI:
        return CiscoIOS(NetconfCliSession(host, user, password))
    return CiscoIOS(SshCliSession(host, user, password))


def _shorten(text: str) -> str:
    """Cut long device output and say so."""
    max_chars = 8000
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}\n[gekürzt: {len(text)} Zeichen insgesamt]"


class CiscoClient:
    """Run the operations of the tools on a device given by its address."""

    def __init__(
        self, settings: Settings, *, factory: DeviceFactory = _build_device
    ) -> None:
        """Store the settings, the factory is replaced in tests."""
        self._settings: Settings = settings
        self._factory: DeviceFactory = factory
        # Only valid within one process.
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._write_tasks: set[asyncio.Task[ChangeResult]] = set()

    def _build_device_for(
        self, host: str, transport: ShowTransport = ShowTransport.SSH
    ) -> CiscoIOS:
        """Create a device, only show commands may use another transport."""
        return self._factory(host, self._settings, transport)

    async def show(self, host: str, commands: Sequence[str]) -> str:
        """Run checked show commands in one session."""
        async with self._build_device_for(
            host, self._settings.cisco_show_transport
        ) as device:
            results = await device.show(commands)
        blocks = []
        for command, result in results.items():
            logger.debug("output of %r on %s:\n%s", command, host, result.data)
            mark = " (vom Gerät abgelehnt)" if result.failed else ""
            blocks.append(f"### {command}{mark}\n{_shorten(result.data)}")
        return "\n\n".join(blocks)

    async def ping(
        self, host: str, destination: str, source_interface: str | None, count: int
    ) -> str:
        """Ping destination from the device."""
        async with self._build_device_for(host) as device:
            output = await device.ping(destination, source_interface, count)
        logger.debug("ping of %s from %s:\n%s", destination, host, output)
        return _shorten(output)

    async def write(self, host: str, commands: Sequence[str]) -> ChangeResult:
        """Apply approved commands, unconfirmed changes are rolled back.

        The change runs in its own task: if the client cancels the call, the
        task goes on and keeps the device locked until it is done.
        """
        task = asyncio.create_task(self._write_with_lock(host, commands))
        self._write_tasks.add(task)
        task.add_done_callback(self._write_tasks.discard)
        return await asyncio.shield(task)

    async def _write_with_lock(
        self, host: str, commands: Sequence[str]
    ) -> ChangeResult:
        """Run one change at a time per device and log its outcome."""
        async with self._locks[host]:
            result = await self._apply_change(host, commands)
        logger.info(
            "write on %s: %r -> %s %s",
            host,
            list(commands),
            result.status,
            result.detail,
        )
        return result

    async def _apply_change(self, host: str, commands: Sequence[str]) -> ChangeResult:
        """Change under a revert timer, netdevices confirms or rolls back."""
        try:
            async with self._build_device_for(host) as device:
                return await device.apply_confirmed("\n".join(commands), REVERT_MINUTES)
        except NetdeviceError as err:
            # Only opening raises, apply_confirmed reports failures in its result.
            return ChangeResult(ChangeStatus.ABORTED, str(err))
