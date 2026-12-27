"""Tests for building devices."""

import pytest

from netdevices.factory import create_device
from netdevices.models.platform import Platform
from netdevices.platforms.ios import CiscoIOS
from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.netconf_cli_session import NetconfCliSession
from netdevices.sessions.netconf_yang_session import NetconfYangSession
from netdevices.sessions.ssh_cli_session import SshCliSession


@pytest.mark.parametrize(
    ("platform", "device_type", "session_type"),
    [
        (Platform.IOSXE, CiscoIOSXE, NetconfYangSession),
        (Platform.IOS_NETCONF, CiscoIOS, NetconfCliSession),
        (Platform.IOS_SSH, CiscoIOS, SshCliSession),
    ],
)
def test_platform_gets_its_session(
    platform: Platform, device_type: type, session_type: type
) -> None:
    """Every platform is paired with its session, without connecting."""
    device = create_device(platform, "r1", "user", "secret")

    assert isinstance(device, device_type)
    assert isinstance(vars(device)["_session"], session_type)
