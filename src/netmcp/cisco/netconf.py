"""Work around netdevices failing on show commands without output."""

from collections.abc import Sequence
from xml.etree import ElementTree

from netdevices.exceptions import NetdeviceReplyError
from netdevices.models.config import DataFormat
from netdevices.models.show import ShowResult
from netdevices.sessions.common import (
    check_output,
    show_command,
    show_result,
    translate_errors,
)
from netdevices.sessions.netconf_cli_session import NetconfCliSession, _show_payload


def parse_item_outputs(reply: str) -> list[str]:
    """Return one output per <item> of a reply, empty if it has no <response>."""
    try:
        root = ElementTree.fromstring(reply)
    except ElementTree.ParseError as err:
        raise NetdeviceReplyError(f"reply is not valid XML: {err}") from err
    return [
        (item.findtext("{*}response") or "").strip("\n")
        for item in root.iterfind(".//{*}item")
    ]


class LegacyNetconfSession(NetconfCliSession):
    """NETCONF CLI session which accepts empty show output."""

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands with a single request."""
        conn = self._connection()
        check_output(output)
        full = [show_command(command) for command in commands]
        with translate_errors(self._host, "show"):
            result = await conn.raw_rpc_async(payload=_show_payload(full))
        outputs = parse_item_outputs(self._check(result).result)
        if len(outputs) != len(full):
            raise NetdeviceReplyError("reply does not answer every show command")
        return {
            command: show_result(command, text, output)
            for command, text in zip(full, outputs, strict=True)
        }
