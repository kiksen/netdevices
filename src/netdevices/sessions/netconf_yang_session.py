"""NETCONF session for YANG modelled data."""

from collections.abc import Sequence
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError

from scrapli.netconf import DatastoreType, FilterType

from ..exceptions import NetdeviceReplyError
from ..models.config import DataFormat, DeviceConfig
from ..models.show import ShowResult
from .common import translate_errors
from .netconf_session import NC_NS, BaseNetconfSession


def _strip_indentation(element: minidom.Element) -> None:
    """Remove whitespace-only text between elements, keeping leaf values."""
    children = list(element.childNodes)
    elements = [c for c in children if c.nodeType == Node.ELEMENT_NODE]
    if not elements:
        return
    for child in children:
        if child.nodeType == Node.TEXT_NODE and not child.data.strip():
            element.removeChild(child)
    for child in elements:
        _strip_indentation(child)


def _pretty_data(reply: str) -> str:
    """Return the <data> element of an <rpc-reply> as indented XML."""
    try:
        root = minidom.parseString(reply).documentElement
    except ExpatError as err:
        raise NetdeviceReplyError(f"reply is not valid XML: {err}") from err
    if root is None or not (found := root.getElementsByTagNameNS(NC_NS, "data")):
        raise NetdeviceReplyError("reply contains no <data> element")
    data = found[0]
    # Namespaces declared on <rpc-reply> would be lost together with it.
    for name, value in root.attributes.items():
        is_namespace = name == "xmlns" or name.startswith("xmlns:")
        if is_namespace and not data.hasAttribute(name):
            data.setAttribute(name, value)
    _strip_indentation(data)
    return data.toprettyxml(indent="  ")


class NetconfYangSession(BaseNetconfSession):
    """NETCONF session exchanging YANG modelled XML."""

    async def get_config(self, source: str = "running") -> DeviceConfig:
        """Return the running configuration as XML."""
        conn = self._connection()
        with translate_errors(self._host, "get-config"):
            result = await conn.get_config_async(source=DatastoreType.RUNNING)
        content = _pretty_data(self._check(result).result)
        return DeviceConfig(DataFormat.XML, content)

    async def get(self, subtree: str) -> str:
        """Return the data matching a subtree filter as indented <data> XML."""
        conn = self._connection()
        with translate_errors(self._host, "get"):
            result = await conn.get_async(
                filter_=subtree, filter_type=FilterType.SUBTREE
            )
        return _pretty_data(self._check(result).result)

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Apply a configuration snippet to the running datastore.

        continue_on_error has no effect, it only matches the other sessions.
        """
        conn = self._connection()
        with translate_errors(self._host, "edit-config"):
            result = await conn.edit_config_async(
                config=config, target=DatastoreType.RUNNING
            )
        self._check(result)

    async def show(
        self, commands: Sequence[str], output: DataFormat = DataFormat.CLI
    ) -> dict[str, ShowResult]:
        """Raise, NETCONF-YANG has no command line."""
        raise NotImplementedError("NETCONF-YANG runs no show commands, use get")
