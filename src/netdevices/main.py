import asyncio

from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.netconf_yang_session import NetconfYangSession


async def main() -> None:

    host = "devnetsandboxiosxec9k.cisco.com"
    username = "christia"
    password = "wSt072&5tGG^MN"

    # session = IosDummySession(host="123.123.123.123", port=22)
    session = NetconfYangSession(host, username, password, port=22)

    async with CiscoIOSXE(session) as device_connect:
        config = await device_connect.get_config()
        print(config.content)


asyncio.run(main())
