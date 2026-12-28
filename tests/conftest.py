"""Fakes shared by the tests."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import httpx2
import pytest
from netdevices.models.change import ChangeResult, ChangeStatus
from netdevices.models.config import DataFormat, DeviceConfig
from netdevices.models.show import ShowResult
from netdevices.platforms.ios import CiscoIOS
from netdevices.ports.session import ConfigSession
from pydantic import SecretStr

from netmcp.cisco.client import CiscoClient
from netmcp.config import Settings, ShowTransport
from netmcp.netbox import NetboxResolver


@dataclass
class FakeDevice:
    """A device which records what happens and fails on request."""

    calls: list[str] = field(default_factory=list)
    errors: dict[str, Exception] = field(default_factory=dict)

    def step(self, name: str, detail: str = "") -> None:
        """Record a call and raise the error planned for it."""
        self.calls.append(f"{name} {detail}".rstrip())
        if name in self.errors:
            raise self.errors[name]

    transports: list[ShowTransport] = field(default_factory=list)

    def connect(
        self, host: str, settings: Settings, transport: ShowTransport
    ) -> CiscoIOS:
        """Act as the device factory."""
        self.transports.append(transport)
        return CiscoIOS(FakeSession(self))


class FakeSession(ConfigSession):
    """One connection to the fake device."""

    def __init__(self, device: FakeDevice) -> None:
        """Remember where to record."""
        self.device: FakeDevice = device

    async def open(self) -> None:
        """Connect."""
        self.device.step("open")

    async def close(self) -> None:
        """Disconnect."""
        self.device.step("close")

    async def get_config(self) -> DeviceConfig:
        """Not used by netmcp."""
        raise NotImplementedError

    async def write_mem(self) -> None:
        """netmcp never saves."""
        raise NotImplementedError

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """netmcp never changes without the revert timer."""
        raise NotImplementedError

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Answer every command."""
        self.device.step("show")
        return {c: ShowResult("out", DataFormat.CLI, False) for c in commands}

    async def ping(self, ip: str, source: str | None = None, count: int = 5) -> str:
        """Record the ping."""
        self.device.step("ping", f"{ip} {source} {count}")
        return "!!!!!"

    async def apply_confirmed(self, config: str, minutes: int = 2) -> ChangeResult:
        """Record the guarded change."""
        self.device.step("apply", f"{minutes} {config!r}")
        return ChangeResult(ChangeStatus.CONFIRMED)


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep variables of the developer's shell out of the tests."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def settings() -> Settings:
    """Settings without any real secret."""
    return Settings(
        netbox_url="http://netbox",
        netbox_token=SecretStr("token"),
        cisco_user="user",
        cisco_pass=SecretStr("secret"),
    )


@pytest.fixture
def device() -> FakeDevice:
    """A fresh fake device."""
    return FakeDevice()


@pytest.fixture
def cisco(settings: Settings, device: FakeDevice) -> CiscoClient:
    """A client talking to the fake device."""
    return CiscoClient(settings, factory=device.connect)


def netbox_handler(
    results: list[dict[str, object]],
) -> Callable[[httpx2.Request], httpx2.Response]:
    """Answer every NetBox request with these devices."""

    def handle(request: httpx2.Request) -> httpx2.Response:
        """Return the list reply."""
        return httpx2.Response(200, json={"results": results})

    return handle


@pytest.fixture
def resolver() -> NetboxResolver:
    """A resolver knowing one device."""
    lab: dict[str, object] = {"name": "lab", "primary_ip4": {"address": "192.0.2.1/24"}}
    return NetboxResolver(
        "http://netbox", "token", transport=httpx2.MockTransport(netbox_handler([lab]))
    )
