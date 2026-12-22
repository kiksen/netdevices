from ..ports.device import DeviceConnect


class CiscoIOSXE(DeviceConnect):
    def open(self):
        print("Forti opend")

    def close(self):
        print("Forti closed")

    def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen Fortinet"}
