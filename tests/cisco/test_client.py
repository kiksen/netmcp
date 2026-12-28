"""Tests of the client around netdevices."""

import asyncio

import pytest
from netdevices.exceptions import NetdeviceConnectionError
from netdevices.models.change import ChangeResult, ChangeStatus

from netmcp.cisco.client import CiscoClient
from netmcp.cisco.results import build_outcome_text
from netmcp.config import Settings, ShowTransport
from tests.conftest import FakeDevice


async def test_write_hands_all_lines_to_netdevices(
    cisco: CiscoClient, device: FakeDevice
) -> None:
    """One guarded change with the lines in order, then the session closes."""
    result = await cisco.write("192.0.2.1", ["interface Lo1", "description x"])
    assert result.status is ChangeStatus.CONFIRMED
    assert device.calls == ["open", "apply 2 'interface Lo1\\ndescription x'", "close"]


async def test_failed_login_changes_nothing(
    cisco: CiscoClient, device: FakeDevice
) -> None:
    """Without a session there is no change."""
    device.errors["open"] = NetdeviceConnectionError("no route")
    result = await cisco.write("192.0.2.1", ["hostname x"])
    assert result == ChangeResult(ChangeStatus.ABORTED, "no route")
    assert device.calls == ["open"]


@pytest.mark.parametrize(
    ("status", "text"),
    [
        (ChangeStatus.CONFIRMED, "nicht in der startup-config"),
        (ChangeStatus.ABORTED, "nichts geändert: why"),
        (ChangeStatus.ROLLED_BACK, "ZURÜCKGEROLLT: why"),
        (ChangeStatus.ROLLBACK_PENDING, "why Das Gerät rollt nach 2 Minuten"),
        (ChangeStatus.UNKNOWN, "why Nicht erneut schreiben"),
    ],
)
def test_outcome_text(status: ChangeStatus, text: str) -> None:
    """Every outcome tells the agent what it means."""
    detail = "" if status is ChangeStatus.CONFIRMED else "why"
    assert text in build_outcome_text(ChangeResult(status, detail))


async def test_cancel_keeps_write_running(
    cisco: CiscoClient, device: FakeDevice
) -> None:
    """A cancelled call does not stop the change."""
    call = asyncio.create_task(cisco.write("192.0.2.1", ["hostname x"]))
    await asyncio.sleep(0)
    call.cancel()
    with pytest.raises(asyncio.CancelledError):
        await call
    await asyncio.gather(*cisco._write_tasks)
    assert "close" in device.calls


async def test_output_is_shortened(cisco: CiscoClient) -> None:
    """Show output is labelled by its command."""
    assert await cisco.show("192.0.2.1", ["show clock"]) == "### show clock\nout"


async def test_only_show_uses_the_configured_transport(
    settings: Settings, device: FakeDevice
) -> None:
    """Ping and changes always go over SSH."""
    netconf = settings.model_copy(
        update={"cisco_show_transport": ShowTransport.NETCONF_CLI}
    )
    client = CiscoClient(netconf, factory=device.connect)
    await client.show("192.0.2.1", ["show clock"])
    await client.ping("192.0.2.1", "192.0.2.9", None, 1)
    await client.write("192.0.2.1", ["hostname x"])
    assert device.transports == [
        ShowTransport.NETCONF_CLI,
        ShowTransport.SSH,
        ShowTransport.SSH,
    ]
