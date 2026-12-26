import asyncio
import json
import logging
import sys

from pydantic import ValidationError

from netdevices.exceptions import NetdeviceError, NetdeviceTimeoutError
from netdevices.models.config import DataFormat, EditMode, InterfaceConfig
from netdevices.platforms.ios import CiscoIOS
from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.ports.device import DeviceConnect, DeviceConnectEdit
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.netconf_yang_session import NetconfYangSession
from netdevices.sessions.ssh_cli_session import SshCliSession
from netdevices.settings import Settings

logger = logging.getLogger(__name__)


def create_device(
    platform: str, host: str, username: str, password: str, timeout: int = 15
) -> DeviceConnect | DeviceConnectEdit:
    """Build the platform together with its matching session."""
    match platform:
        case "ios":
            return CiscoIOS(
                NetconfCliSession(host, username, password, port=22, timeout=timeout)
            )
        case "ios-ssh":
            return CiscoIOS(SshCliSession(host, username, password, timeout=timeout))
        case "iosxe":
            return CiscoIOSXE(
                NetconfYangSession(host, username, password, timeout=timeout)
            )
        case _:
            raise ValueError(f"unknown platform: {platform}")


async def show_example(device: CiscoIOS) -> None:
    """Print show outputs as CLI text and filter one of them as JSON."""
    # "show" is optional, the results are keyed by the full command.
    results = await device.show(["clock", "show ip interface brief"])
    for command, result in results.items():
        print(f"### {command}\n{result.data}")

    results = await device.show(["ip interface brief"], DataFormat.JSON)
    brief = results["show ip interface brief"]
    # Without a matching template the data stays CLI text.
    if brief.format is DataFormat.JSON:
        up = [row for row in json.loads(brief.data) if row["proto"] == "up"]
        for row in up:
            print(f"up: {row['interface']} {row['ip_address']}")


async def main() -> None:
    """Print the configuration of the device."""
    settings = Settings()
    platform = "ios-ssh"

    async with create_device(
        platform,
        settings.host,
        settings.username,
        settings.password.get_secret_value(),
    ) as device:
        config = await device.get_config()
        print(config.content)

        # if isinstance(device, CiscoIOS):
        #            await show_example(device)

        if isinstance(device, DeviceConnectEdit):
            clicommands = """
                ip access-list standard exe
                10 permit 10.1.1.0 0.0.0.255
                20 permit 10.2.1.0 0.0.0.255
                """

            await device.edit_config(clicommands)

            int = InterfaceConfig(
                "GigabitEthernet1/0/5",
                "description hallo",
                DataFormat.CLI,
                EditMode.MERGE,
            )
            await device.edit_interface(int)

            int_result = await device.show(
                ["show cdp neigbours detail"],
                output=DataFormat.JSON,
            )

            print(len(int_result))


try:
    asyncio.run(main())
except ValidationError as err:
    logger.error("Settings are incomplete, see .env.example: %s", err)
    sys.exit(1)
except NetdeviceTimeoutError as err:
    logger.error("Timeout: %s", err)
    sys.exit(1)
except NetdeviceError as err:
    logger.error("%s", err)
    sys.exit(1)
