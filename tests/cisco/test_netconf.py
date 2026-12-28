"""Tests of the NETCONF CLI reply parsing."""

from netmcp.cisco.netconf import parse_item_outputs

REPLY = (
    '<rpc-reply message-id="1" xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
    "<data><cli-oper-data-block>"
    "<item><show>clock</show><response>\n12:00</response></item>"
    "<item><show>ip route | include x</show></item>"
    "</cli-oper-data-block></data></rpc-reply>"
)


def test_command_without_output() -> None:
    """A missing response element is an empty output."""
    assert parse_item_outputs(REPLY) == ["12:00", ""]
