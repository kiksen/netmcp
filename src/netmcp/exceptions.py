"""Errors shared by the whole package.

FastMCP passes the text of a ToolError to the agent and logs one line for it,
other exceptions are logged with their traceback.
"""

from fastmcp.exceptions import ToolError


class GuardError(ToolError):
    """The input is not allowed."""
