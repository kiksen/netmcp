"""What the agent is told about the outcome of a change."""

from typing import Final

from netdevices.models.change import ChangeResult, ChangeStatus

from netmcp.cisco.client import REVERT_MINUTES

_AFTER_TIMER: Final = f"nach {REVERT_MINUTES} Minuten"
# What the agent is told about each outcome: headline and advice.
_OUTCOMES: Final = {
    ChangeStatus.CONFIRMED: (
        "OK",
        "Änderung bestätigt. Sie ist nicht in der startup-config gespeichert.",
    ),
    ChangeStatus.ABORTED: ("ABGEBROCHEN, nichts geändert", ""),
    ChangeStatus.ROLLED_BACK: ("ZURÜCKGEROLLT", ""),
    ChangeStatus.ROLLBACK_PENDING: (
        "NICHT BESTÄTIGT, Rollback durch Timer",
        f"Das Gerät rollt {_AFTER_TIMER} selbst zurück. Lesend prüfen.",
    ),
    ChangeStatus.UNKNOWN: (
        "STATUS UNBEKANNT",
        (
            "Nicht erneut schreiben. Unbestätigte Änderungen rollt das Gerät "
            f"{_AFTER_TIMER} zurück, danach lesend prüfen."
        ),
    ),
}


def build_outcome_text(result: ChangeResult) -> str:
    """Format the outcome of a change for the agent."""
    headline, advice = _OUTCOMES[result.status]
    text = " ".join(part for part in (result.detail, advice) if part)
    return f"{headline}: {text}"
