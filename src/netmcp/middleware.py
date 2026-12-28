"""Debug logging of the tool calls."""

import getpass
import logging
import time

import mcp_types
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult

logger = logging.getLogger(__name__)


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
        except Exception:
            logger.debug("call %s failed", call.name, exc_info=True)
            raise
        finally:
            logger.debug("call %s took %.2fs", call.name, time.monotonic() - start)
        logger.debug("result of %s: %s", call.name, result)
        return result
