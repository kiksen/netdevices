"""Data model for device configurations."""

from dataclasses import dataclass
from enum import StrEnum


class ConfigFormat(StrEnum):
    """Format of the configuration text."""

    XML = "xml"
    CLI = "cli"


@dataclass(frozen=True, slots=True)
class DeviceConfig:
    """Configuration of a device together with its format."""

    format: ConfigFormat
    content: str


class EditMode(StrEnum):
    """How a new interface configuration treats the existing one."""

    MERGE = "merge"
    REPLACE = "replace"
