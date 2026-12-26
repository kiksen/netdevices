from collections.abc import Sequence

from ..models.config import DeviceConfig
from ..ports.device import DeviceConnectEdit
from ..sessions.netconf_cli_session import NetconfCliSession
from ..sessions.ssh_cli_session import SshCliSession


class CiscoIOS(DeviceConnectEdit):
    def __init__(self, session: NetconfCliSession | SshCliSession):
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def edit_interface(self, interface_name: str, config: str) -> None:
        """Configure an interface."""

        await self._session.edit_config("edit interface")

    async def edit_config(
        self, commands: Sequence[str], *, continue_on_error: bool = False
    ) -> None:
        """Apply commands to the running configuration.

        See the edit_config of the session for continue_on_error.
        """
        await self._session.edit_config(commands, continue_on_error=continue_on_error)

    async def get_neighbours(self) -> dict[str, str]:
        return await self._session.get_neighbours()

    async def get_config(self) -> DeviceConfig:
        """Return the configuration."""
        return await self._session.get_config()

    async def show(self, commands: list[str]) -> dict[str, str]:

        return await self._session.show(commands)
