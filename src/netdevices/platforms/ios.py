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

        print(f"Cisco IOS - Editing ios interface {interface_name}")

        return True

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im alten IOS"}
