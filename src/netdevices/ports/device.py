from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any, Self


class NetconfSession:
    def __init__(self, connection: Callable[..., Any], **params: Any):
        pass


class DeviceConnect(ABC):
    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @abstractmethod
    def get_neighbours(self) -> dict[str, str]: ...


class DeviceConnectEdit(DeviceConnect):
    @abstractmethod
    def edit_interface(self, interface_name: str, config: str) -> bool: ...
