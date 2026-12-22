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
    def edit_interface(self, interface_name: str, config: str) -> bool: ...

    @abstractmethod
    def get_neighbours(self) -> dict[str, str]: ...


class CiscoIOS(DeviceConnect):
    def open(self):
        print("Cisco IOS opend")

    def close(self):
        print("Cisco IOS closed")

    def edit_interface(self, interface_name: str, config: str) -> bool:

        print(f"Cisco IOS - Editing ios interface {interface_name}")

        return True

    def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im alten IOS"}


class CiscoIOSXE(DeviceConnect):
    def open(self):
        print("Cisco IOS-XE opend")

    def close(self):
        print("Cisco IOS-XE closed")

    def edit_interface(self, interface_name: str, config: str) -> bool:

        print(f"Cisco IOS-XE - Editing ios interface {interface_name}")

        return True

    def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen iOS-XE"}


print("Start")
device = CiscoIOSXE()

with device as d:
    d.edit_interface("GigabitEthernet1/0/1", "hallo")
