"""Data model for device configurations."""

from dataclasses import dataclass
from enum import StrEnum


class DataFormat(StrEnum):
    """Format of a configuration or of command output."""

    XML = "xml"
    CLI = "cli"
    JSON = "json"


@dataclass(frozen=True, slots=True)
class DeviceConfig:
    """Configuration of a device together with its format."""

    format: DataFormat
    content: str


class EditMode(StrEnum):
    """How a new interface configuration treats the existing one."""

    MERGE = "merge"
    REPLACE = "replace"


@dataclass(frozen=True, slots=True)
class InterfaceConfig:
    """Configuration to apply to one interface.

    CLI content holds one command per line, without the "interface" line. XML
    content names the interface and the operation itself, so mode stays MERGE.
    """

    name: str
    content: str
    format: DataFormat = DataFormat.CLI
    mode: EditMode = EditMode.MERGE
