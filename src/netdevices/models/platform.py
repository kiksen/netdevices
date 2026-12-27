"""The platforms netdevices can talk to."""

from enum import StrEnum


class Platform(StrEnum):
    """Operating system of a device together with the way to reach it."""

    IOSXE = "iosxe"
    IOS_NETCONF = "ios-netconf"
    IOS_SSH = "ios-ssh"
