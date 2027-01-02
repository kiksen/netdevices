import asyncio
from functools import wraps


def retry(
    retry_exceptions: tuple[type[Exception], ...], retry_count: int, wait_add: int = 2
):
    """
    retry_count - how often do you want to retry
    how much time do you want to wait longer each time
    """

    def decorator(func):

        @wraps(func)
        async def myinner(*args, **kwargs):
            # print(type(args))
            # print(type(kwargs))
            counter = 0

            ret = None

            while counter < retry_count:
                try:
                    ret = await func(*args, **kwargs)
                except retry_exceptions:
                    counter += 1
                    await asyncio.sleep(counter * wait_add)
                    # print(f"{counter} {e}")

            return ret

        return myinner

    return decorator
