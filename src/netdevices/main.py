import asyncio

from netdevices.platforms.iosxe import CiscoIOSXE
from netdevices.sessions.scrapli_session import ScrapliSession


async def main():

    host = "devnetsandboxiosxec9k.cisco.com"
    username = "christia"
    password = "xxxxxxxxxxxxxx"

    # session = IosDummySession(host="123.123.123.123", port=22)
    session = ScrapliSession(host, username, password)

    async with CiscoIOSXE(session) as device_connect:
        text = await device_connect.get_config()
        print(text)


asyncio.run(main())
