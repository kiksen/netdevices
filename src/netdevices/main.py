import asyncio
import logging
import sys

from netdevices.exceptions import NetdeviceError, NetdeviceTimeoutError
from netdevices.platforms.ios import CiscoIOS
from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.ports.device import DeviceConnect, DeviceConnectEdit
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.netconf_yang_session import NetconfYangSession
from netdevices.sessions.ssh_cli_session import SshCliSession

logger = logging.getLogger(__name__)


def create_device(
    platform: str, host: str, username: str, password: str
) -> DeviceConnect | DeviceConnectEdit:
    """Build the platform together with its matching session."""
    match platform:
        case "ios":
            return CiscoIOS(NetconfCliSession(host, username, password, port=22))
        case "ios-ssh":
            return CiscoIOS(SshCliSession(host, username, password))
        case "iosxe":
            return CiscoIOSXE(NetconfYangSession(host, username, password))
        case _:
            raise ValueError(f"unknown platform: {platform}")


async def main() -> None:
    """Print the configuration of the device."""
    host = "devnetsandboxiosxec9k.cisco.com"
    username = "christia"
    password = "5Yta6#2_cVNVv"
    platform = "ios"

    async with create_device(platform, host, username, password) as device:
        config = await device.get_config()
        print(config.content)
        # no ip access-list standard exe
        clicommands = """
template test
no description """
        await device.edit_config(clicommands.splitlines())


try:
    asyncio.run(main())
except NetdeviceTimeoutError as err:
    logger.error("Timeout: %s", err)
    sys.exit(1)
except NetdeviceError as err:
    logger.error("%s", err)
    sys.exit(1)
