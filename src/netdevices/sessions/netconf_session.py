"""Connection handling shared by the NETCONF sessions."""

from typing import Final

from scrapli import AuthOptions, Netconf
from scrapli.netconf_result import Result

NC_NS: Final = "urn:ietf:params:xml:ns:netconf:base:1.0"


class NetconfSessionError(Exception):
    """Raised if the session is not open, an RPC fails or a reply is unusable."""


class BaseNetconfSession:
    """Async NETCONF connection to a single device."""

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
            raise NetconfSessionError(f"session to {self._host} is not open")
        return self._conn

    def _check(self, result: Result) -> Result:
        """Raise if the device answered with an RPC error."""
        if result.failed:
            raise NetconfSessionError(
                f"RPC to {self._host} failed: {result.rpc_errors}"
            )
        return result
