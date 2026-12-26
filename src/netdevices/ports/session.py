"""Interface of the sessions a platform can work with."""

from abc import ABC, abstractmethod

from ..models.config import DeviceConfig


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
    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration to the device."""
