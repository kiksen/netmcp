"""Read the REST API of FortiGates."""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Final

import httpx2

from netmcp.guards import GuardError, mac_formats

DEFAULT_LIMIT: Final = 50
MAX_CHARS: Final = 20_000
_MAC: Final = re.compile(
    r"\b(?:[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}"
    r"|[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\b"
)

type Params = dict[str, str | int | list[str]]


class FortiGateError(Exception):
    """The FortiGate did not deliver a usable answer."""


def _plain_macs(text: str) -> str:
    """Lower the text and write every MAC address without separators."""
    return _MAC.sub(lambda m: re.sub(r"[.:-]", "", m.group()), text.lower())


def _search_term(search: str) -> str:
    """Return the text to look for, a MAC address in its plain form."""
    try:
        return mac_formats(search).cisco.replace(".", "")
    except GuardError:
        return search.lower()


def _entries(payload: object) -> list[object]:
    """Return the entries of a reply, whatever shape its results have."""
    if not isinstance(payload, dict) or "results" not in payload:
        # With vdom=* the reply is a list with one object per VDOM.
        return payload if isinstance(payload, list) else [payload]
    results = payload["results"]
    if isinstance(results, list):
        return results
    # monitor/system/interface keys its entries by interface name.
    if (
        isinstance(results, dict)
        and results
        and all(isinstance(value, dict) for value in results.values())
    ):
        return list(results.values())
    return [results]


def format_reply(
    payload: object,
    *,
    search: str | None,
    fields: Sequence[str] | None,
    limit: int,
) -> str:
    """Filter and shorten a reply and say how much of it is shown."""
    entries = _entries(payload)
    if search:
        term = _search_term(search)
        entries = [
            entry
            for entry in entries
            if term in _plain_macs(json.dumps(entry, ensure_ascii=False))
        ]
    shown: list[str] = []
    size = 0
    for entry in entries[:limit]:
        if fields and isinstance(entry, dict):
            entry = {key: entry[key] for key in fields if key in entry}
        line = json.dumps(entry, ensure_ascii=False)
        if size + len(line) > MAX_CHARS:
            if not shown:
                shown.append(f"{line[:MAX_CHARS]} [gekürzt]")
            break
        shown.append(line)
        size += len(line) + 1
    header = f"treffer: {len(entries)}, gezeigt: {len(shown)}"
    return "\n".join([header, *shown])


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
        ip: str,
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
                response = await client.get(f"https://{ip}/api/v2/{path}", params=query)
            if response.status_code != 200:
                raise FortiGateError(f"{ip} answered HTTP {response.status_code}")
            payload: object = response.json()
        except (httpx2.HTTPError, ValueError) as err:
            raise FortiGateError(f"request to {ip} failed: {err}") from err
        return format_reply(payload, search=search, fields=fields, limit=limit)
