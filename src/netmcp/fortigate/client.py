"""Read the REST API of FortiGates."""

from collections.abc import Mapping, Sequence
from typing import Final

import httpx2
from fastmcp.exceptions import ToolError

from netmcp.exceptions import GuardError
from netmcp.fortigate.format import format_reply

DEFAULT_LIMIT: Final = 50
type Params = dict[str, str | int | list[str]]


class FortiGateError(ToolError):
    """The FortiGate did not deliver a usable answer."""


class FortiGateClient:
    """GET requests with one read-only token for all FortiGates."""

    def __init__(
        self,
        token: str,
        *,
        verify_tls: bool = True,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """Store the token, the transport is meant for tests."""
        self._verify_tls: bool = verify_tls
        # A header, so that the token never shows up in an URL or its errors.
        self._headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
        self._transport: httpx2.AsyncBaseTransport | None = transport

    async def get(
        self,
        host: str,
        path: str,
        *,
        params: Params | None = None,
        search: str | None = None,
        fields: Sequence[str] | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> str:
        """Read a checked path, redirects are not followed."""
        if limit < 1:
            raise GuardError("limit must be at least 1")
        query: Mapping[str, str | int | list[str]] = params or {}
        if any(key.lower() == "access_token" for key in query):
            raise GuardError("the parameter access_token is not allowed")
        try:
            async with httpx2.AsyncClient(
                headers=self._headers,
                transport=self._transport,
                timeout=30,
                follow_redirects=False,
                verify=self._verify_tls,
            ) as client:
                response = await client.get(
                    f"https://{host}/api/v2/{path}", params=query
                )
            if response.status_code != 200:
                raise FortiGateError(f"{host} answered HTTP {response.status_code}")
            payload: object = response.json()
        except (httpx2.HTTPError, ValueError) as err:
            raise FortiGateError(f"request to {host} failed: {err}") from err
        return format_reply(payload, search=search, fields=fields, limit=limit)
