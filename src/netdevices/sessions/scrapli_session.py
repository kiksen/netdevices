"""NETCONF session based on the NETCONF driver shipped with scrapli."""

from typing import Final
from xml.etree import ElementTree as ET

from scrapli import AuthOptions, Netconf
from scrapli.netconf import DatastoreType, FilterType
from scrapli.netconf_result import Result

NC_DATA: Final = "{urn:ietf:params:xml:ns:netconf:base:1.0}data"


class ScrapliSessionError(Exception):
    """Raised if the session is not open or the device rejects an RPC."""


class ScrapliSession:
    """Async NETCONF session to a single device."""

    def __init__(
        self, host: str, username: str, password: str, port: int = 830
    ) -> None:
        """Store the connection parameters without connecting."""
        self._host: str = host
        self._port: int = port
        self._auth: AuthOptions = AuthOptions(username=username, password=password)
        self._conn: Netconf | None = None

    async def open(self) -> None:
        """Connect to the device, unless a connection already exists."""
        if self._conn is None:
            conn = Netconf(self._host, port=self._port, auth_options=self._auth)
            await conn.open_async()
            self._conn = conn

    async def close(self) -> None:
        """Close the connection, if there is one."""
        if self._conn is not None:
            conn, self._conn = self._conn, None
            await conn.close_async()

    def _connection(self) -> Netconf:
        """Return the open connection or raise."""
        if self._conn is None:
            raise ScrapliSessionError(f"session to {self._host} is not open")
        return self._conn

    def _check(self, result: Result) -> Result:
        """Raise if the device answered with an RPC error."""
        if result.failed:
            raise ScrapliSessionError(
                f"RPC to {self._host} failed: {result.rpc_errors}"
            )
        return result

    def _data(self, result: Result) -> ET.Element | None:
        """Return the <data> element of a successful reply."""
        root = ET.fromstring(self._check(result).result)
        return root.find(NC_DATA)

    async def get_config(self) -> ET.Element | None:
        """Return the running configuration."""
        conn = self._connection()
        return self._data(await conn.get_config_async(source=DatastoreType.RUNNING))

    async def get(self, subtree: str) -> ET.Element | None:
        """Return the data matching a subtree filter."""
        conn = self._connection()
        return self._data(
            await conn.get_async(filter_=subtree, filter_type=FilterType.SUBTREE)
        )

    async def edit_config(self, config: str) -> None:
        """Apply a configuration snippet to the running datastore."""
        conn = self._connection()
        self._check(
            await conn.edit_config_async(config=config, target=DatastoreType.RUNNING)
        )
