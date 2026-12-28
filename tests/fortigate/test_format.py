"""Tests of the reply filtering."""

import pytest

from netmcp.fortigate.format import MAX_REPLY_CHARS, format_reply


@pytest.mark.parametrize("search", ["AABB.CC00.1122", "aa-bb-cc-00-11-22"])
def test_search_ignores_mac_notation(search: str) -> None:
    """Every notation finds the entry, fields are reduced."""
    payload = {
        "results": [
            {"mac": "aa:bb:cc:00:11:22", "ip": "192.0.2.5"},
            {"mac": "aa:bb:cc:00:11:33", "ip": "192.0.2.6"},
        ]
    }
    text = format_reply(payload, search=search, fields=["ip"], limit=50)
    assert text == 'treffer: 1, gezeigt: 1\n{"ip": "192.0.2.5"}'


def test_limits() -> None:
    """Limit and size cap what is shown, not what is counted."""
    payload = {"results": [{"name": "x" * 1000} for _ in range(100)]}
    text = format_reply(payload, search=None, fields=None, limit=50)
    assert len(text) <= MAX_REPLY_CHARS + 100
    assert text.startswith("treffer: 100, gezeigt: 19\n")
    assert format_reply(payload, search=None, fields=None, limit=2).startswith(
        "treffer: 100, gezeigt: 2\n"
    )


def test_results_keyed_by_name() -> None:
    """A dictionary of objects counts as several entries."""
    payload = {"results": {"port1": {"name": "port1"}, "port2": {"name": "port2"}}}
    text = format_reply(payload, search="port2", fields=None, limit=50)
    assert text == 'treffer: 1, gezeigt: 1\n{"name": "port2"}'
