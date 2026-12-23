import asyncio

from netdevices.platforms.ios import CiscoIOS
from netdevices.sessions.ios_dummy_session import IosDummySession


async def main():

    session = IosDummySession(host="123.123.123.123", port=22)

    device_connect = CiscoIOS(session)

    cdpn = await device_connect.get_neighbours()

    print(cdpn)


asyncio.run(main())
