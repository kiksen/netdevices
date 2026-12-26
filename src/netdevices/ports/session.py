"""Interface of the sessions a platform can work with."""

from typing import Protocol

from ..models.config import DeviceConfig


class ConfigSession(Protocol):
    """Session that can be opened, closed and asked for its configuration."""

    async def open(self) -> None:
        """Connect to the device."""

    async def close(self) -> None:
        """Close the connection."""

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration."""
        ...

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration to the device."""
