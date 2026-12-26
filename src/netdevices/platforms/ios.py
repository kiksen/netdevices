from ..models.config import DeviceConfig, EditMode
from ..ports.device import DeviceConnectEdit
from ..ports.session import ConfigSession


class CiscoIOS(DeviceConnectEdit):
    def __init__(self, session: ConfigSession):
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def edit_interface(
        self, interface_name: str, config: str, mode: EditMode = EditMode.MERGE
    ) -> None:
        """Apply CLI commands, one per line, to an interface.

        EditMode.REPLACE resets the interface to its defaults first.
        """
        lines = [f"interface {interface_name}", config]
        if mode is EditMode.REPLACE:
            lines.insert(0, f"default interface {interface_name}")
        await self._session.edit_config("\n".join(lines))

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply CLI commands, one per line, to the running configuration.

        See the edit_config of the session for continue_on_error.
        """
        await self._session.edit_config(config, continue_on_error=continue_on_error)

    async def get_neighbours(self) -> dict[str, str]:
        return await self._session.get_neighbours()

    async def get_config(self) -> DeviceConfig:
        """Return the configuration."""
        return await self._session.get_config()

    async def show(self, commands: list[str]) -> dict[str, str]:

        return await self._session.show(commands)
