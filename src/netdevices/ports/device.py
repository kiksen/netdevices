from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Any, Self

from ..models.config import DataFormat, DeviceConfig, InterfaceConfig
from ..models.show import ShowResult


class NetconfSession:
    def __init__(self, connection: Callable[..., Any], **params: Any):
        pass


class DeviceConnect(ABC):
    @abstractmethod
    async def open(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    async def __aenter__(self) -> Self:
        await self.open()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    @abstractmethod
    async def get_neighbours(self) -> dict[str, str]: ...

    @abstractmethod
    async def get_interface(self, name: str) -> InterfaceConfig | None:
        """Return the configuration of an interface, None if it does not exist."""

    @abstractmethod
    async def get_config(self) -> DeviceConfig: ...

    @abstractmethod
    async def write_mem(self) -> None:
        """Save the running configuration or raise NetdeviceError."""

    @abstractmethod
    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands, see ConfigSession.show."""


class DeviceConnectEdit(DeviceConnect):
    @abstractmethod
    async def edit_interface(self, interface: InterfaceConfig) -> list[str]:
        """Configure an interface or raise NetdeviceError.

        Returns the lines describing the change, none if nothing changed. Which
        lines these are depends on the platform.
        """

    @abstractmethod
    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration to the device or raise NetdeviceError.

        The platform decides what config holds: CLI commands, one per line, or XML.
        """
