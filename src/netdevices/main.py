import asyncio

from rich import print

from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.ios_dummy_session import IosDummySession


async def main():

    session = IosDummySession(host="123.123.123.123", port=22)

    async with CiscoIOS(session) as device_connect:
        cdpn = await device_connect.get_neighbours()

        print("Nachbarn |", cdpn)

        show_commands = await device_connect.show([""])
        print("Show |", show_commands)


asyncio.run(main())
