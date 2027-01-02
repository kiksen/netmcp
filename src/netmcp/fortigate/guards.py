"""Check what may be read from a FortiGate."""

import re

from netmcp.exceptions import GuardError


def check_fgt_path(path: str) -> None:
    """Raise unless the path below /api/v2/ may be read.

    It starts with cmdb/, monitor/ or log/, has no encoding or traversal and is
    not below monitor/system/config/, which hands out backups.
    """
    # No "%", "?" or "#": nothing can be smuggled in by encoding.
    if not re.fullmatch(r"[A-Za-z0-9_.:@() \-/]+", path):
        raise GuardError(f"path contains forbidden characters: {path!r}")
    if ".." in path or "//" in path:
        raise GuardError("'..' and '//' are not allowed in a path")
    parts = path.removesuffix("/").split("/")
    if parts[0] not in ("cmdb", "monitor", "log"):
        raise GuardError("path must start with cmdb/, monitor/ or log/")
    if any(part in ("", ".") or part != part.strip() for part in parts):
        raise GuardError(f"not a clean path: {path!r}")
    # These endpoints hand out whole configuration backups.
    if [part.lower() for part in parts[:3]] == ["monitor", "system", "config"]:
        raise GuardError("monitor/system/config/ is blocked")
