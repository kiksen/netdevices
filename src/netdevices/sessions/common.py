"""Helpers shared by the sessions."""

from collections.abc import Generator, Sequence
from contextlib import contextmanager
from typing import Final

from scrapli.exceptions import FFIException, ScrapliException, TimeoutException

from ..exceptions import (
    NetdeviceAuthenticationError,
    NetdeviceConnectionError,
    NetdeviceError,
    NetdeviceTimeoutError,
)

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
    # scrapli wraps the actual exception in an FFIException.
    cause = err.args[0] if isinstance(err, FFIException) else err
    message = str(cause).lower()
    if isinstance(cause, TimeoutException) or any(
        marker in message for marker in _TIMEOUT_MARKERS
    ):
        return NetdeviceTimeoutError
    if any(marker in message for marker in _AUTH_MARKERS):
        return NetdeviceAuthenticationError
    return NetdeviceConnectionError


@contextmanager
def translate_errors(host: str, action: str) -> Generator[None]:
    """Turn scrapli exceptions of the enclosed action into netdevices errors.

    Covers connection, timeout and login failures. Errors printed by the device,
    such as "% Invalid input", raise no exception and are not checked here.

    Wraps a scrapli ssh operation in try except block
    """
    try:
        yield
    except ScrapliException as err:
        raise _error_type(err)(f"{action} on {host} failed: {err}") from err


def strip_commands(commands: Sequence[str]) -> list[str]:
    """Drop leading blank lines and trailing blank lines and "end"."""
    lines = list(commands)
    while lines and not lines[0].strip():
        del lines[0]
    while lines and lines[-1].strip() in ("", "end"):
        lines.pop()
    return lines


def reject_line_breaks(commands: Sequence[str]) -> None:
    """Raise if a command contains a line break."""
    # A line break would smuggle in an additional command.
    if any("\n" in command or "\r" in command for command in commands):
        raise ValueError("a command must not contain line breaks")
