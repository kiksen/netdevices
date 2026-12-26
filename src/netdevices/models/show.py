"""Data model for the output of show commands."""

from dataclasses import dataclass

from .config import DataFormat


@dataclass(frozen=True, slots=True)
class ShowResult:
    """Output of one show command."""

    data: str
    format: DataFormat
    failed: bool
