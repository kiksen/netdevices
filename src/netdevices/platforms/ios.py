import re
from collections.abc import Sequence

from ..exceptions import NetdeviceReplyError, NetdeviceRpcError
from ..models.config import DataFormat, DeviceConfig, EditMode, InterfaceConfig
from ..models.show import ShowResult
from ..ports.device import DeviceConnectEdit
from ..ports.session import ConfigSession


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
        compared as text, so write them as "show run" prints them. An interface
        that does not exist yet is created without resetting it.
        """
        if interface.format is not DataFormat.CLI:
            raise ValueError("IOS expects CLI commands")

        lines = [line for line in interface.content.splitlines() if line.strip()]
        wanted = {line.strip() for line in lines} - {"end"}
        current = await self._interface_lines(interface.name)

        commands = [f"interface {interface.name}", *lines]
        if interface.mode is EditMode.REPLACE:
            if current == wanted:
                return []
            # "default interface" fails for an interface that does not exist.
            if current is not None:
                commands.insert(0, f"default interface {interface.name}")
        elif current is not None and wanted <= current:
            return []
        await self._session.edit_config("\n".join(commands))
        return commands

    async def _interface_lines(self, name: str) -> set[str] | None:
        """Return the config lines of an interface, None if it does not exist."""
        results = await self._session.show([f"running-config interface {name}"])
        (result,) = results.values()
        if result.failed:
            # Only this message means "no such interface", anything else is an error.
            if "% Invalid input" in result.data:
                return None
            raise NetdeviceRpcError(f"reading interface {name} failed: {result.data}")
        # The device prints the full name, also if it was abbreviated.
        block = re.search(r"^interface .*((?:\n .*)*)", result.data, re.MULTILINE)
        if block is None:
            raise NetdeviceReplyError(f"no configuration of interface {name} in reply")
        return {line.strip() for line in block[1].split("\n")[1:]}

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

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands, see ConfigSession.show."""
        return await self._session.show(commands, output)
