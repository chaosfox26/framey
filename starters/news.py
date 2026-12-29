import asyncio

import framey_api as fy


async def call(method, arg):
    for number in range(1, 6):
        fy.events.emit("number", number)
        await asyncio.sleep(0.5)
    return {"ok": True}
