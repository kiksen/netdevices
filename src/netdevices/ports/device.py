from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any, Self

from ..models.config import DeviceConfig, InterfaceConfig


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
    async def get_config(self) -> DeviceConfig: ...


class DeviceConnectEdit(DeviceConnect):
    @abstractmethod
    async def edit_interface(self, interface: InterfaceConfig) -> list[str]:
        """Configure an interface or raise NetdeviceError.

        Returns the lines sent to the device, none if nothing had to change.
        """

    @abstractmethod
    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration to the device or raise NetdeviceError.

        The platform decides what config holds: CLI commands, one per line, or XML.
        """
