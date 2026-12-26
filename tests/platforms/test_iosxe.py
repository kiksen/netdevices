"""Tests for the Cisco IOS-XE adapter, with the session mocked out."""

import asyncio
from unittest.mock import MagicMock

import pytest

from netdevices.models.config import DataFormat, EditMode, InterfaceConfig
from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.netconf_yang_session import NetconfYangSession


def test_edit_config_passes_the_snippet_on() -> None:
    """The session receives the XML unchanged."""
    session = MagicMock(spec=NetconfYangSession)

    asyncio.run(CiscoIOSXE(session).edit_config("<config>\n</config>"))

    session.edit_config.assert_awaited_once_with(
        "<config>\n</config>", continue_on_error=False
    )


def test_edit_interface_passes_only_the_snippet_on() -> None:
    """The name is part of the XML, the session gets the XML alone."""
    session = MagicMock(spec=NetconfYangSession)
    interface = InterfaceConfig("Gi1/0/1", "<config/>", DataFormat.XML)

    asyncio.run(CiscoIOSXE(session).edit_interface(interface))

    session.edit_config.assert_awaited_once_with("<config/>")


@pytest.mark.parametrize(
    "interface",
    [
        InterfaceConfig("Gi1/0/1", "shutdown"),
        InterfaceConfig("Gi1/0/1", "<config/>", DataFormat.XML, EditMode.REPLACE),
    ],
)
def test_edit_interface_refuses_what_it_cannot_do(interface: InterfaceConfig) -> None:
    """CLI and a replace mode would be misunderstood, so nothing is sent."""
    session = MagicMock(spec=NetconfYangSession)

    with pytest.raises(ValueError):
        asyncio.run(CiscoIOSXE(session).edit_interface(interface))

    session.edit_config.assert_not_awaited()


def test_show_is_left_to_the_session() -> None:
    """The adapter hands commands and format through."""
    session = MagicMock(spec=NetconfYangSession)

    asyncio.run(CiscoIOSXE(session).show(["clock"]))

    session.show.assert_awaited_once_with(["clock"], DataFormat.CLI)


def test_get_interface_is_not_implemented() -> None:
    """The caller learns that IOS-XE cannot read a single interface."""
    session = MagicMock(spec=NetconfYangSession)

    with pytest.raises(NotImplementedError):
        asyncio.run(CiscoIOSXE(session).get_interface("Gi1/0/1"))
