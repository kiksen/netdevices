import re

from ..models.config import ConfigFormat, DeviceConfig, EditMode, InterfaceConfig
from ..ports.device import DeviceConnectEdit
from ..ports.session import ConfigSession


def _interface_lines(config: str, name: str) -> set[str] | None:
    """Return the lines of an interface in the config, None if it is not there."""
    block = re.search(
        rf"^interface {re.escape(name)}[ \t\r]*$((?:\n .*)*)", config, re.MULTILINE
    )
    return {line.strip() for line in block[1].split("\n")[1:]} if block else None


class CiscoIOS(DeviceConnectEdit):
    def __init__(self, session: ConfigSession):
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def edit_interface(self, interface: InterfaceConfig) -> list[str]:
        """Apply CLI commands to an interface, unless it already has them.

        MERGE sends nothing if every line exists. REPLACE sends nothing if the
        interface holds exactly these lines, else it is reset first. Lines are
        compared as text, so write them and the name as "show run" prints them.
        """
        if interface.format is not ConfigFormat.CLI:
            raise ValueError("IOS expects CLI commands")
        lines = [line for line in interface.content.splitlines() if line.strip()]
        wanted = {line.strip() for line in lines} - {"end"}
        current = _interface_lines((await self.get_config()).content, interface.name)

        commands = [f"interface {interface.name}", *lines]
        if interface.mode is EditMode.REPLACE:
            if current == wanted:
                return []
            commands.insert(0, f"default interface {interface.name}")
        elif current is not None and wanted <= current:
            return []
        await self._session.edit_config("\n".join(commands))
        return commands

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
