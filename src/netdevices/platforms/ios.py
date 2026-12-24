from ..ports.device import DeviceConnectEdit
from ..sessions.ios_dummy_session import IosDummySession


class CiscoIOS(DeviceConnectEdit):
    def __init__(self, session: IosDummySession):
        self._session = session

    async def open(self):
        print("Cisco IOS opend")

    async def close(self):
        print("Cisco IOS closed")

    async def edit_interface(self, interface_name: str, config: str) -> bool:

        await self._session.edit_config("edit interface")
        return True

    async def get_neighbours(self) -> dict[str, str]:
        return await self._session.get_neighbours()

    async def show(self, commands: list[str]) -> dict[str, str]:

        return await self._session.show(commands)
