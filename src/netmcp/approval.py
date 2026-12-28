"""Ask the user before a change, in both eras of the MCP protocol."""

import secrets
from typing import Final

from fastmcp import Context
from fastmcp.exceptions import ToolError
from mcp.shared.exceptions import MCPError
from mcp_types import (
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    InputRequiredResult,
)
from mcp_types.version import MODERN_PROTOCOL_VERSIONS

APPROVE: Final = "ausführen"
REJECT: Final = "abbrechen"
_REQUEST_KEY: Final = "bestaetigung"
_CHOICE_FIELD: Final = "entscheidung"


class Approver:
    """Get the user's approval for exactly one described change."""

    def __init__(self) -> None:
        """Start without open questions."""
        # Nonce of an open question -> change it was asked for.
        self._pending: dict[str, str] = {}

    async def approve(
        self, ctx: Context, message: str, title: str, change_id: str
    ) -> bool | InputRequiredResult:
        """Return the decision, or the question the client has to answer first.

        title labels the choice field. change_id identifies what would be done.
        An answer only counts for the change it was asked for, and only once.
        """
        request = ctx.request_context
        if request is not None and request.protocol_version in MODERN_PROTOCOL_VERSIONS:
            return self._ask_by_result(ctx, message, title, change_id)
        try:
            result = await ctx.elicit(message, [APPROVE, REJECT], response_title=title)
        except MCPError as err:
            raise ToolError(f"nothing written, elicitation failed: {err}") from err
        return result.action == "accept" and result.data == APPROVE

    def _ask_by_result(
        self, ctx: Context, message: str, title: str, change_id: str
    ) -> bool | InputRequiredResult:
        """Ask by returning a result, read the answer in the next call."""
        responses = ctx.input_responses
        if responses is None or _REQUEST_KEY not in responses:
            return self._build_question(message, title, change_id)
        nonce = ctx.request_state
        if nonce is None or self._pending.pop(nonce, None) != change_id:
            return False
        answer = responses[_REQUEST_KEY]
        return (
            isinstance(answer, ElicitResult)
            and answer.action == "accept"
            and answer.content is not None
            and answer.content.get(_CHOICE_FIELD) == APPROVE
        )

    def _build_question(
        self, message: str, title: str, change_id: str
    ) -> InputRequiredResult:
        """Build the question and remember what it is about."""
        max_pending = 100
        while len(self._pending) >= max_pending:
            del self._pending[next(iter(self._pending))]
        nonce = secrets.token_hex(16)
        self._pending[nonce] = change_id
        schema = {
            "type": "object",
            "properties": {
                _CHOICE_FIELD: {
                    "type": "string",
                    "title": title,
                    "enum": [APPROVE, REJECT],
                }
            },
            "required": [_CHOICE_FIELD],
        }
        params = ElicitRequestFormParams(message=message, requested_schema=schema)
        return InputRequiredResult(
            input_requests={_REQUEST_KEY: ElicitRequest(params=params)},
            # FastMCP seals the state, the client cannot read or alter it.
            request_state=nonce,
        )
