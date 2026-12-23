from ..ports.device import DeviceConnectEdit


class CiscoIOSXE(DeviceConnectEdit):
    async def open(self):
        print("Cisco IOS-XE opend")

    async def close(self):
        print("Cisco IOS-XE closed")

    async def edit_interface(self, interface_name: str, config: str) -> bool:

        print(f"Cisco IOS-XE - Editing ios interface {interface_name}")

        return True

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen iOS-XE"}
