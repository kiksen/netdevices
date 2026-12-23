from ..ports.device import DeviceConnect


class CiscoIOSXE(DeviceConnect):

    def __init__(self, )
    async def open(self):
        print("Forti opend")

    async def close(self):
        print("Forti closed")

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen Fortinet"}
