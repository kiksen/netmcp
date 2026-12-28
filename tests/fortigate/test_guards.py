"""Tests of the FortiGate path check."""

import pytest

from netmcp.errors import GuardError
from netmcp.fortigate.guards import check_fgt_path


@pytest.mark.parametrize(
    "path",
    [
        "cmdb/firewall/policy",
        "monitor/system/status",
        "log/disk/traffic/forward",
        "cmdb/firewall/address/My Net",
    ],
)
def test_allowed_path(path: str) -> None:
    """The three API trees may be read."""
    assert check_fgt_path(path) == path


@pytest.mark.parametrize(
    "path",
    [
        "monitor/system/config/backup",
        "monitor/system/Config/backup",
        "monitor/system/config",
        "monitor/./system/config/backup",
        "monitor//system/config/backup",
        "cmdb/../logincheck",
        "monitor/system/%63onfig/backup",
        "monitor/system/status?access_token=x",
        "/cmdb/firewall/policy",
        "api/v2/cmdb",
        "",
    ],
)
def test_forbidden_path(path: str) -> None:
    """Blocked and disguised paths are rejected."""
    with pytest.raises(GuardError):
        check_fgt_path(path)
