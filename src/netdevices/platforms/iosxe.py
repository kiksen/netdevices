from collections.abc import Sequence

from ..models.config import DataFormat, DeviceConfig, EditMode, InterfaceConfig
from ..models.show import ShowResult
from ..ports.device import DeviceConnectEdit
from ..ports.session import ConfigSession


class CiscoIOSXE(DeviceConnectEdit):
    def __init__(self, session: ConfigSession) -> None:
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def get_interface(self, name: str) -> InterfaceConfig | None:
        """Raise, reading a single interface over YANG is not implemented."""
        raise NotImplementedError("IOS-XE reads no single interface, use get_config")

    async def edit_interface(self, interface: InterfaceConfig) -> list[str]:
        """Send the XML that configures an interface, without comparing it."""
        if interface.format is not DataFormat.XML:
            raise ValueError("IOS-XE expects XML")
        if interface.mode is not EditMode.MERGE:
            raise ValueError('for XML, set operation="replace" inside the XML')
        await self._session.edit_config(interface.content)
        return interface.content.splitlines()

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply an XML snippet to the running configuration."""
        await self._session.edit_config(config, continue_on_error=continue_on_error)

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen iOS-XE"}

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration."""
        return await self._session.get_config()

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands, which a NETCONF-YANG session refuses."""
        return await self._session.show(commands, output)
