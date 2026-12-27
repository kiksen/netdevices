"""Build a device for a platform."""

from .models.platform import Platform
from .platforms.ios import CiscoIOS
from .platforms.iosxe import CiscoIOSXE
from .ports.device import DeviceConnect, DeviceConnectEdit
from .sessions.netconf_cli_session import NetconfCliSession
from .sessions.netconf_yang_session import NetconfYangSession
from .sessions.ssh_cli_session import SshCliSession


def create_device(
    platform: Platform, host: str, username: str, password: str, timeout: int = 15
) -> DeviceConnect | DeviceConnectEdit:
    """Build the platform together with its matching session."""
    match platform:
        case Platform.IOS_NETCONF:
            return CiscoIOS(
                NetconfCliSession(host, username, password, port=22, timeout=timeout)
            )
        case Platform.IOS_SSH:
            return CiscoIOS(SshCliSession(host, username, password, timeout=timeout))
        case Platform.IOSXE:
            return CiscoIOSXE(
                NetconfYangSession(host, username, password, timeout=timeout)
            )
