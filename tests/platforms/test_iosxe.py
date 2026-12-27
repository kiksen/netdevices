"""Tests for the Cisco IOS-XE adapter, with the session mocked out."""

import asyncio
from unittest.mock import MagicMock
from xml.dom import minidom

import pytest

from netdevices.models.config import (
    DataFormat,
    DeviceConfig,
    EditMode,
    InterfaceConfig,
)
from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.netconf_session import NC_NS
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
    session = _session(NATIVE)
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

    session.get_config.assert_not_awaited()
    session.edit_config.assert_not_awaited()


def test_show_is_left_to_the_session() -> None:
    """The adapter hands commands and format through."""
    session = MagicMock(spec=NetconfYangSession)

    asyncio.run(CiscoIOSXE(session).show(["clock"]))

    session.show.assert_awaited_once_with(["clock"], DataFormat.CLI)


def _session(data: str) -> MagicMock:
    """Build a session whose get-config answers with this <data> content."""
    session = MagicMock(spec=NetconfYangSession)
    session.get_config.return_value = DeviceConfig(
        DataFormat.XML,
        f'<data xmlns="{NC_NS}" xmlns:x="urn:x">{data}</data>',
    )
    return session


NATIVE = (
    '<native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native"><interface>'
    "<GigabitEthernet><name>1/0/5</name><description>x:y</description>"
    "</GigabitEthernet></interface></native>"
)


@pytest.mark.parametrize(
    ("given", "kind", "number"),
    [
        ("Gi1/0/5", "GigabitEthernet", "1/0/5"),
        ("gigabitethernet 1/0/5", "GigabitEthernet", "1/0/5"),
        ("po1", "Port-channel", "1"),
        ("Te1/1/1.100", "TenGigabitEthernet", "1/1/1.100"),
    ],
)
def test_get_interface_filters_for_the_interface(
    given: str, kind: str, number: str
) -> None:
    """The filter names type and number, however the name is written."""
    session = _session(NATIVE)

    found = asyncio.run(CiscoIOSXE(session).get_interface(given))

    assert found is not None
    assert found.name == f"{kind}{number}"
    subtree = session.get_config.await_args.args[0]
    assert f"<{kind}><name>{number}</name></{kind}>" in subtree


def test_get_interface_returns_a_config_document() -> None:
    """<native> is wrapped in <config>, prefixes of values stay declared."""
    device = CiscoIOSXE(_session(NATIVE))

    found = asyncio.run(device.get_interface("Gi1/0/5"))

    assert found is not None
    assert found.format is DataFormat.XML
    root = minidom.parseString(found.content).documentElement
    assert root is not None
    assert (root.tagName, root.namespaceURI) == ("config", NC_NS)
    assert root.getAttribute("xmlns:x") == "urn:x"
    assert NATIVE.partition("<interface>")[2] in found.content


def test_get_interface_of_a_missing_one() -> None:
    """An empty reply means there is no such interface."""
    device = CiscoIOSXE(_session(""))

    assert asyncio.run(device.get_interface("Loopback9")) is None


@pytest.mark.parametrize("name", ["", "Gi", "1/0/5", "Gi1/0/5<x/>"])
def test_get_interface_refuses_invalid_names(name: str) -> None:
    """Nothing that is not an interface name ends up in the filter."""
    session = _session(NATIVE)

    with pytest.raises(ValueError):
        asyncio.run(CiscoIOSXE(session).get_interface(name))

    session.get_config.assert_not_awaited()


def test_edit_interface_accepts_what_get_interface_returns() -> None:
    """The result of reading can be sent back unchanged."""
    session = _session(NATIVE)
    device = CiscoIOSXE(session)
    found = asyncio.run(device.get_interface("Gi1/0/5"))
    assert found is not None

    asyncio.run(device.edit_interface(found))

    session.edit_config.assert_awaited_once_with(found.content)


def _reply(native: str) -> DeviceConfig:
    """Build the get-config result holding this <native> element."""
    return DeviceConfig(DataFormat.XML, f'<data xmlns="{NC_NS}">{native}</data>')


def _indented(description: str) -> str:
    """Build an indented <native> element with this description."""
    return (
        '<native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">\n'
        f"<description>{description}</description>\n"
        "</native>"
    )


@pytest.mark.parametrize(
    ("before", "after", "changed"),
    [
        (_indented("a"), _indented("a"), []),
        (
            _indented("a"),
            _indented("b"),
            ["-<description>a</description>", "+<description>b</description>"],
        ),
        ("", "", []),
    ],
)
def test_edit_interface_returns_what_changed(
    before: str, after: str, changed: list[str]
) -> None:
    """The XML is sent in any case, the result compares both readings."""
    session = MagicMock(spec=NetconfYangSession)
    session.get_config.side_effect = [_reply(before), _reply(after)]
    interface = InterfaceConfig("Gi1/0/1", "<config/>", DataFormat.XML)

    result = asyncio.run(CiscoIOSXE(session).edit_interface(interface))

    assert result == changed
    session.edit_config.assert_awaited_once_with("<config/>")


def test_edit_interface_reports_a_new_interface() -> None:
    """All lines of a created interface count as added."""
    session = MagicMock(spec=NetconfYangSession)
    session.get_config.side_effect = [_reply(""), _reply(_indented("a"))]
    interface = InterfaceConfig("Loopback9", "<config/>", DataFormat.XML)

    result = asyncio.run(CiscoIOSXE(session).edit_interface(interface))

    assert "+<description>a</description>" in result
    assert all(line.startswith("+") for line in result)


def test_write_mem_is_left_to_the_session() -> None:
    """The adapter only hands the request through."""
    session = MagicMock(spec=NetconfYangSession)

    asyncio.run(CiscoIOSXE(session).write_mem())

    session.write_mem.assert_awaited_once_with()
