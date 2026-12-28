"""Tests of the MAC notations."""

import pytest

from netmcp.errors import GuardError
from netmcp.mac import mac_formats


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
