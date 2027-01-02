"""Tests of the MAC notations."""

import pytest

from netmcp.exceptions import GuardError
from netmcp.mac.mac import build_mac_formats


@pytest.mark.parametrize("mac", ["AA:BB:CC:00:11:22", "aabb.cc00.1122"])
def test_mac(mac: str) -> None:
    """Both notations come out."""
    result = build_mac_formats(mac)
    assert result.cisco == "aabb.cc00.1122"
    assert result.fortigate == "aa:bb:cc:00:11:22"


def test_bad_mac() -> None:
    """Not a MAC."""
    with pytest.raises(GuardError):
        build_mac_formats("aabb")
