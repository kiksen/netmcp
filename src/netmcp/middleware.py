"""Debug logging of the tool calls."""

import getpass
import logging
import time
import traceback
from pathlib import Path

import mcp_types
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult

logger = logging.getLogger(__name__)


def _build_error_summary(err: Exception) -> str:
    """Give type, text and deepest netmcp line of an error in one line."""
    # FastMCP wraps unexpected exceptions in a ToolError, the cause is the origin.
    origin = err.__cause__ if type(err) is ToolError and err.__cause__ else err
    middleware = Path(__file__)
    package = middleware.parent
    own = [
        frame
        for frame in traceback.extract_tb(origin.__traceback__)
        if Path(frame.filename).is_relative_to(package)
        and Path(frame.filename) != middleware
    ]
    where = f" ({Path(own[-1].filename).name}:{own[-1].lineno})" if own else ""
    return f"{type(origin).__name__}: {origin}{where}"


class DebugLog(Middleware):
    """Log every tool call with parameters, result, duration and errors."""

    async def on_call_tool(
        self,
        context: MiddlewareContext[mcp_types.CallToolRequestParams],
        call_next: CallNext[mcp_types.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        """Log around one tool call."""
        call = context.message
        user = getpass.getuser()
        logger.debug("call %s by %s: %s", call.name, user, call.arguments)
        start = time.monotonic()
        try:
            result = await call_next(context)
        except Exception as err:
            logger.debug("call %s failed: %s", call.name, _build_error_summary(err))
            raise
        finally:
            logger.debug("call %s took %.2fs", call.name, time.monotonic() - start)
        logger.debug("result of %s: %s", call.name, result)
        return result
