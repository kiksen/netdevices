import re
from collections.abc import Sequence

from ..exceptions import NetdeviceReplyError, NetdeviceRpcError
from ..models.change import ChangeResult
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

        lines = [
            line.strip() for line in interface.content.splitlines() if line.strip()
        ]
        wanted = set(lines) - {"end"}
        found = await self.get_interface(interface.name)
        current = (
            None
            if found is None
            else {line.strip() for line in found.content.splitlines()}
        )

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

    async def get_interface(self, name: str) -> InterfaceConfig | None:
        """Return the CLI config of an interface, None if it does not exist.

        The name of the result is the full one, also if name is abbreviated. The
        content holds the lines below "interface" in the order of the device.
        """
        results = await self._session.show([f"running-config interface {name}"])
        (result,) = results.values()
        if result.failed:
            # Only this message means "no such interface", anything else is an error.
            if "% Invalid input" in result.data:
                return None
            raise NetdeviceRpcError(f"reading interface {name} failed: {result.data}")
        # The device prints the full name, also if it was abbreviated.
        block = re.search(r"^interface (\S+).*((?:\n .*)*)", result.data, re.MULTILINE)
        if block is None:
            raise NetdeviceReplyError(f"no configuration of interface {name} in reply")
        # One space is the indentation of the block, deeper levels keep theirs.
        lines = [line.removeprefix(" ").rstrip() for line in block[2].split("\n")[1:]]
        return InterfaceConfig(block[1], "\n".join(lines))

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply CLI commands, one per line, to the running configuration.

        See the edit_config of the session for continue_on_error.
        """
        await self._session.edit_config(config, continue_on_error=continue_on_error)

    async def apply_confirmed(self, config: str, minutes: int = 2) -> ChangeResult:
        """Change under a revert timer (SSH only), see the session."""
        return await self._session.apply_confirmed(config, minutes)

    async def get_revert_timer_status(self) -> str:
        """Return the CLI output about the revert timer (SSH only)."""
        return await self._session.get_revert_timer_status()

    async def edit_config_with_revert(self, config: str, minutes: int) -> None:
        """Change with the revert timer running (SSH only), see the session."""
        await self._session.edit_config_with_revert(config, minutes)

    async def confirm_config(self) -> None:
        """Keep an unconfirmed change (SSH only), see the session."""
        await self._session.confirm_config()

    async def revert_config(self) -> None:
        """Undo an unconfirmed change now (SSH only), see the session."""
        await self._session.revert_config()

    async def ping(self, ip: str, source: str | None = None, count: int = 5) -> str:
        """Ping from the device (not with NETCONF-YANG), see the session."""
        return await self._session.ping(ip, source, count)

    async def write_mem(self) -> None:
        """Save the running configuration, see the session."""
        await self._session.write_mem()

    async def get_config(self) -> DeviceConfig:
        """Return the configuration."""
        return await self._session.get_config()

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands, see ConfigSession.show."""
        return await self._session.show(commands, output)
