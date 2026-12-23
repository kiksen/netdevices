"""Dummy IOS session that answers without a device."""

from typing import Any


class IosDummySession:
    """Async stand-in for a real IOS session."""

    def __init__(self, **params: Any) -> None:
        """Store the connection parameters."""
        self._params = params

    async def open(self) -> None:
        """Pretend to connect."""
        print("IosDummySession is now open!")

    async def close(self) -> None:
        """Pretend to disconnect."""
        print("IosDummySession is now closed")

    async def get_config(self) -> str:
        """Return a dummy configuration."""
        return "get_config: is some ios dummy config dude!"

    async def get(self, subtree: str) -> str:
        """Return dummy data, ignoring the filter."""
        return "get_config: is some ios dummy config dude!"

    async def edit_config(self, config: str) -> None:
        """Ignore the configuration snippet."""
