"""Tests for the Cisco IOS-XE adapter, with the session mocked out."""

import asyncio
from unittest.mock import MagicMock

from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.netconf_yang_session import NetconfYangSession


def test_edit_config_passes_the_snippet_on() -> None:
    """The session receives the XML unchanged."""
    session = MagicMock(spec=NetconfYangSession)

    asyncio.run(CiscoIOSXE(session).edit_config("<config>\n</config>"))

    session.edit_config.assert_awaited_once_with(
        "<config>\n</config>", continue_on_error=False
    )
