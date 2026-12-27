"""Cisco IOS-XE, configured over NETCONF-YANG."""

import re
from collections.abc import Sequence
from difflib import unified_diff
from typing import Final
from xml.dom import minidom

from ..models.config import DataFormat, DeviceConfig, EditMode, InterfaceConfig
from ..models.show import ShowResult
from ..ports.device import DeviceConnectEdit
from ..sessions.netconf_session import NC_NS
from ..sessions.netconf_yang_session import NetconfYangSession

_NATIVE_NS: Final = "http://cisco.com/ns/yang/Cisco-IOS-XE-native"
_INTERFACE_NAME: Final = re.compile(
    r"^(?P<type>[A-Za-z][A-Za-z-]*?)\s*(?P<number>\d+(?:/\d+)*(?:\.\d+)?)$"
)
_TYPES: Final = (
    "FastEthernet",
    "GigabitEthernet",
    "TenGigabitEthernet",
    "TwentyFiveGigE",
    "FortyGigabitEthernet",
    "HundredGigE",
    "Port-channel",
    "Vlan",
    "BDI",
    "Loopback",
    "Tunnel",
)
_ALIASES: Final = {
    "fa": "FastEthernet",
    "gi": "GigabitEthernet",
    "gig": "GigabitEthernet",
    "te": "TenGigabitEthernet",
    "ten": "TenGigabitEthernet",
    "twe": "TwentyFiveGigE",
    "fo": "FortyGigabitEthernet",
    "hu": "HundredGigE",
    "po": "Port-channel",
    "vl": "Vlan",
    "lo": "Loopback",
    "tu": "Tunnel",
}


def _split_name(name: str) -> tuple[str, str]:
    """Split an interface name into its YANG type and number.

    "gi1/0/5" gives ("GigabitEthernet", "1/0/5"). Unknown types stay unchanged.
    """
    match = _INTERFACE_NAME.match(name.strip())
    if match is None:
        raise ValueError(f"invalid interface name: {name!r}")
    key = match["type"].lower()
    known = {kind.lower(): kind for kind in _TYPES} | _ALIASES
    return known.get(key, match["type"]), match["number"]


def _config_document(data: str) -> str | None:
    """Turn a get-config reply into a document that edit-config accepts.

    get-config answers with <data>, edit-config wants the same inside <config>.

    Start (reply of get-config):

        <data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
          <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
            ...
          </native>
        </data>

    End (result):

        <config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"
                xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
          <native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native">
            ...
          </native>
        </config>

    So only the outer element is renamed, and the prefix "nc" is declared for
    attributes such as nc:operation="replace". Everything inside stays as it is.
    Without <native>, as for a missing interface, the result is None.
    """
    reply = minidom.parseString(data)
    root = reply.documentElement
    if root is None or not reply.getElementsByTagNameNS(_NATIVE_NS, "native"):
        return None
    root.tagName = "config"
    root.setAttribute("xmlns:nc", NC_NS)
    return root.toxml()


def _changed_lines(
    before: InterfaceConfig | None, after: InterfaceConfig | None
) -> list[str]:
    """Return the lines removed ("-") and added ("+") between two readings."""
    old, new = ([] if i is None else i.content.splitlines() for i in (before, after))
    diff = list(unified_diff(old, new, n=0, lineterm=""))
    # The first two lines name the files, "@@" lines the positions.
    return [line for line in diff[2:] if not line.startswith("@@")]


class CiscoIOSXE(DeviceConnectEdit):
    """IOS-XE device reached over a NETCONF-YANG session."""

    def __init__(self, session: NetconfYangSession) -> None:
        """Store the session without opening it."""
        self._session = session

    async def open(self) -> None:
        await self._session.open()

    async def close(self) -> None:
        await self._session.close()

    async def get_interface(self, name: str) -> InterfaceConfig | None:
        """Return the XML config of an interface, None if it does not exist.

        The name of the result is the full one, also if name is abbreviated. The
        content is a <config> document that edit_interface accepts.
        """
        kind, number = _split_name(name)
        subtree = (
            f'<native xmlns="{_NATIVE_NS}"><interface>'
            f"<{kind}><name>{number}</name></{kind}>"
            "</interface></native>"
        )
        config = await self._session.get_config(subtree)
        content = _config_document(config.content)
        if content is None:
            return None
        return InterfaceConfig(f"{kind}{number}", content, DataFormat.XML)

    async def edit_interface(self, interface: InterfaceConfig) -> list[str]:
        """Send the XML that configures an interface and report what changed.

        The XML is always sent, it alone decides between merge and replace. The
        interface called interface.name is read before and after. The result
        holds the removed ("-") and added ("+") lines of its XML, none if it is
        unchanged. Changes outside of this interface are not seen. An error of
        the second read is raised although the XML was applied.
        """
        if interface.format is not DataFormat.XML:
            raise ValueError("IOS-XE expects XML")
        if interface.mode is not EditMode.MERGE:
            raise ValueError('for XML, set operation="replace" inside the XML')
        before = await self.get_interface(interface.name)
        await self._session.edit_config(interface.content)
        return _changed_lines(before, await self.get_interface(interface.name))

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply an XML snippet to the running configuration."""
        await self._session.edit_config(config, continue_on_error=continue_on_error)

    async def write_mem(self) -> None:
        """Save the running configuration, see the session."""
        await self._session.write_mem()

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbar": "hier und dort im schönen iOS-XE"}

    async def get_config(self) -> DeviceConfig:
        """Return the running configuration."""
        return await self._session.get_config()

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Run show commands, which a NETCONF-YANG session refuses."""
        return await self._session.show(commands, output)
