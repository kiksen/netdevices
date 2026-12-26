"""Connection handling shared by the NETCONF sessions."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from scrapli import AuthOptions, Netconf
from scrapli.exceptions import ScrapliException, TimeoutException
from scrapli.netconf_result import Result

from ..exceptions import (
    NetdeviceAuthenticationError,
    NetdeviceConnectionError,
    NetdeviceError,
    NetdeviceNotOpenError,
    NetdeviceRpcError,
    NetdeviceTimeoutError,
)

logger = logging.getLogger(__name__)

NC_NS: Final = "urn:ietf:params:xml:ns:netconf:base:1.0"

# scrapli reports most failures as OperationException, only the text tells them apart.
_TIMEOUT_MARKERS: Final = ("timeoutexceeded", "timeout exceeded")
_AUTH_MARKERS: Final = (
    "authentication failed",
    "auth failed",
    "authentication methods have failed",
    "seen multiple times",
    "permissiondenied",
)


def _error_type(err: ScrapliException) -> type[NetdeviceError]:
    """Return the netdevices error matching a scrapli error."""
    # FFIException carries the actual exception as its argument.
    cause = err.args[0] if err.args else None
    message = f"{err} {cause}".lower()
    if isinstance(err, TimeoutException) or isinstance(cause, TimeoutException):
        return NetdeviceTimeoutError
    if any(marker in message for marker in _TIMEOUT_MARKERS):
        return NetdeviceTimeoutError
    if any(marker in message for marker in _AUTH_MARKERS):
        return NetdeviceAuthenticationError
    return NetdeviceConnectionError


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
            with self._translate_errors("connect"):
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

    @contextmanager
    def _translate_errors(self, action: str) -> Iterator[None]:
        """Raise scrapli errors of the enclosed action as netdevices errors."""
        try:
            yield
        except ScrapliException as err:
            raise _error_type(err)(f"{action} on {self._host} failed: {err}") from err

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
