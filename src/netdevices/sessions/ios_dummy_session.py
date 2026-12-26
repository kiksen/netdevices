"""Dummy IOS session that answers without a device."""

from typing import Any

from ..models.config import ConfigFormat, DeviceConfig
from ..ports.session import ConfigSession


class IosDummySession(ConfigSession):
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

    async def get_config(self) -> DeviceConfig:
        """Return a dummy configuration."""
        return DeviceConfig(
            ConfigFormat.CLI, "get_config: is some ios dummy config dude!"
        )

    async def get(self, subtree: str) -> str:
        """Return dummy data, ignoring the filter."""
        return "get_config: is some ios dummy config dude!"

    async def edit_config(
        self, config: str, *, continue_on_error: bool = False
    ) -> None:
        """Ignore the configuration snippet."""

    async def get_neighbours(self) -> dict[str, str]:
        return {"Nachbarn": "hier und dort aus der IosDummySession"}

    async def show(self, commands: list[str]) -> dict[str, Any]:
        return {
            "show version": """Cisco IOS Software, Version 15.2(7)E4
Switch uptime is 5 weeks, 2 days""",
            "show cdp neighbors": """Device ID   Local Intrfce   Platform    Port ID
SW2         Gig 0/1         WS-C2960X   Gig 0/2""",
            "show cdp neighbors detail": """-------------------------
Device ID: SW2
Entry address(es):
  IP address: 192.168.1.2
Platform: cisco WS-C2960X-24TS-L,  Capabilities: Switch IGMP
Interface: GigabitEthernet0/1,  Port ID (outgoing port): GigabitEthernet0/2
Holdtime : 155 sec""",
            "show int status": """Port    Name     Status      Vlan   Duplex  Speed  Type
Gi0/1   Uplink   connected   trunk  a-full  a-1000 10/100/1000BaseTX""",
        }
