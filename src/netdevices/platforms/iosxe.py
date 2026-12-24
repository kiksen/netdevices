from typing import Any

from ..ports.device import DeviceConnectEdit
from ..sessions.scrapli_session import ScrapliSession


class CiscoIOSXE(DeviceConnectEdit):
    def __init__(self, session: ScrapliSession):
        self._session = session

    async def open(self):
        await self._session.open()

    async def close(self):
        await self._session.close()

    async def edit_interface(self, interface_name: str, config: str) -> bool:

        print(f"Cisco IOS-XE - Editing ios interface {interface_name}")

        return True

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen iOS-XE"}

    async def get_config(self) -> Any:
        response = await self._session.get_config(source="running")
        print(response)
        return response
