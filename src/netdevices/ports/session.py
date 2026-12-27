"""Interface of the sessions a platform can work with."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from ..models.config import DataFormat, DeviceConfig
from ..models.show import ShowResult


class ConfigSession(ABC):
    """Session that can be opened, closed, read and configured."""

    @abstractmethod
    async def open(self) -> None:
        """Connect to the device."""

    @abstractmethod
    async def close(self) -> None:
        """Close the connection."""

    @abstractmethod
    async def get_config(self) -> DeviceConfig:
        """Return the running configuration."""

    @abstractmethod
    async def write_mem(self) -> None:
        """Save the running configuration as startup configuration."""

    @abstractmethod
    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration to the device."""

    @abstractmethod
    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands and return their output, keyed by the full command.

        The leading "show" of a command is optional. With DataFormat.JSON the data
        is parsed with ntc-templates, it stays CLI text if there is no template.
        """
