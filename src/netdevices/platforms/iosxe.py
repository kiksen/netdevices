from ..models.config import DeviceConfig, EditMode
from ..ports.device import DeviceConnectEdit
from ..ports.session import ConfigSession


class CiscoIOSXE(DeviceConnectEdit):
    def __init__(self, session: ConfigSession) -> None:
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def edit_interface(
        self, interface_name: str, config: str, mode: EditMode = EditMode.MERGE
    ) -> None:
        """Apply an XML snippet that configures an interface.

        The XML names the interface and the operation itself, so interface_name
        and mode have no effect.
        """
        await self._session.edit_config(config)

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
