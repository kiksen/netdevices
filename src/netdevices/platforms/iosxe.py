from ..ports.device import DeviceConnect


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
