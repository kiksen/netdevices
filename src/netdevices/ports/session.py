"""Interface of the sessions a platform can work with."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from ..models.change import ChangeResult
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

    async def ping(self, ip: str, source: str | None = None, count: int = 5) -> str:
        """Ping an address from the device, not every session can."""
        raise NotImplementedError(f"{type(self).__name__} cannot ping")

    async def apply_confirmed(self, config: str, minutes: int = 2) -> ChangeResult:
        """Change under a revert timer, not every session can."""
        raise NotImplementedError(f"{type(self).__name__} has no revert timer")

    async def get_revert_timer_status(self) -> str:
        """Return the state of the revert timer, not every session has one."""
        raise NotImplementedError(f"{type(self).__name__} has no revert timer")

    async def edit_config_with_revert(self, config: str, minutes: int) -> None:
        """Change with the revert timer running, not every session can."""
        raise NotImplementedError(f"{type(self).__name__} has no revert timer")

    async def confirm_config(self) -> None:
        """Keep an unconfirmed change, not every session can."""
        raise NotImplementedError(f"{type(self).__name__} has no revert timer")

    async def revert_config(self) -> None:
        """Undo an unconfirmed change, not every session can."""
        raise NotImplementedError(f"{type(self).__name__} has no revert timer")
