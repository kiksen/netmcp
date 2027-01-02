"""Filter and shorten the replies of a FortiGate."""

import json
import re
from collections.abc import Sequence
from typing import Final

from netmcp.exceptions import GuardError
from netmcp.mac.mac import build_mac_formats

MAX_REPLY_CHARS: Final = 20_000
RE_MAC: Final = re.compile(
    r"\b(?:[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}"
    r"|[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\b"
)


def _strip_mac_separators(text: str) -> str:
    """Lower the text and write every MAC address without separators."""
    return RE_MAC.sub(lambda m: re.sub(r"[.:-]", "", m.group()), text.lower())


def _build_search_term(search: str) -> str:
    """Return the text to look for, a MAC address in its plain form."""
    try:
        return build_mac_formats(search).cisco.replace(".", "")
    except GuardError:
        return search.lower()


def _extract_entries(payload: object) -> list[object]:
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
    entries = _extract_entries(payload)
    if search:
        term = _build_search_term(search)
        entries = [
            entry
            for entry in entries
            if term in _strip_mac_separators(json.dumps(entry, ensure_ascii=False))
        ]
    shown: list[str] = []
    size = 0
    for entry in entries[:limit]:
        if fields and isinstance(entry, dict):
            entry = {key: entry[key] for key in fields if key in entry}
        line = json.dumps(entry, ensure_ascii=False)
        if size + len(line) > MAX_REPLY_CHARS:
            if not shown:
                shown.append(f"{line[:MAX_REPLY_CHARS]} [gekürzt]")
            break
        shown.append(line)
        size += len(line) + 1
    header = f"treffer: {len(entries)}, gezeigt: {len(shown)}"
    return "\n".join([header, *shown])
