"""Data model for the outcome of a guarded configuration change."""

from dataclasses import dataclass
from enum import StrEnum


class ChangeStatus(StrEnum):
    """What became of a change under a revert timer."""

    CONFIRMED = "confirmed"
    ABORTED = "aborted"  # nothing was changed
    ROLLED_BACK = "rolled-back"
    ROLLBACK_PENDING = "rollback-pending"  # the device's timer will undo it
    UNKNOWN = "unknown"  # the connection broke, look before writing again


@dataclass(frozen=True, slots=True)
class ChangeResult:
    """Status of a change and why it ended like that."""

    status: ChangeStatus
    detail: str = ""
