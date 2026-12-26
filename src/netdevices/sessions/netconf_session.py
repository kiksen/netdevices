"""Connection handling shared by the NETCONF sessions."""

import logging
from typing import Final

from scrapli import AuthOptions, Netconf, SessionOptions
from scrapli.exceptions import ScrapliException
from scrapli.netconf_result import Result

from ..exceptions import (
    NetdeviceNotOpenError,
    NetdeviceRpcError,
)
from ..ports.session import ConfigSession
from .common import translate_errors

logger = logging.getLogger(__name__)

NC_NS: Final = "urn:ietf:params:xml:ns:netconf:base:1.0"


class BaseNetconfSession(ConfigSession):
    """Async NETCONF connection to a single device."""

    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        port: int = 830,
        *,
        timeout: int = 30,
    ) -> None:
        """Store the connection parameters without connecting.

        timeout is the limit in seconds for the login and for each operation.
        """
        self._host: str = host
        self._port: int = port
        self._auth: AuthOptions = AuthOptions(username=username, password=password)
        self._timeout: int = timeout
        self._conn: Netconf | None = None

    async def open(self) -> None:
        """Connect to the device, unless a connection already exists."""
        if self._conn is None:
            conn = Netconf(
                self._host,
                port=self._port,
                auth_options=self._auth,
                session_options=SessionOptions(operation_timeout_s=self._timeout),
            )
            with translate_errors(self._host, "connect"):
                await conn.open_async()
            self._conn = conn

    async def close(self) -> None:
        """Close the connection, if there is one."""
        if self._conn is not None:
            conn, self._conn = self._conn, None
            try:
                await conn.close_async()
            except ScrapliException as err:
                # Raising here would hide the error that led to closing.
                logger.warning("closing the session to %s failed: %s", self._host, err)

    def _connection(self) -> Netconf:
        """Return the open connection or raise."""
        if self._conn is None:
            raise NetdeviceNotOpenError(f"session to {self._host} is not open")
        return self._conn

    def _check(self, result: Result) -> Result:
        """Raise if the device answered with an RPC error."""
        if result.failed:
            raise NetdeviceRpcError(f"RPC to {self._host} failed: {result.rpc_errors}")
        return result
