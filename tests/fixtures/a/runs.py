"""A made-up plugin whose functions the page runs by name."""

import asyncio
import threading
import time
from os import getcwd  # noqa: F401  only imported, so it is not the page's

import framey_api as fy

gate = threading.Event()
inside = []


def add(a, b=1):
    return {"sum": a + b, "thread": threading.current_thread() is not threading.main_thread()}


async def add_soon(a, b=1):
    await asyncio.sleep(0)
    return {"sum": a + b, "thread": threading.current_thread() is not threading.main_thread()}


def _secret():
    return "no"


def fails():
    raise ValueError("The folder is gone")


def refuses():
    raise fy.FrameyApiError("no_card", "There is no memory card")


def leaves():
    raise SystemExit(1)


def odd():
    return {1, 2}


def many():
    for number in range(5000):
        fy.progress(number / 5000, "Number %d" % number)
    fy.progress(1)
    gate.wait(30)
    return "all"


def behind_the_gate(number):
    inside.append(number)
    gate.wait(30)
    return number


async def behind_the_gate_soon(number):
    inside.append(number)
    while not gate.is_set():
        await asyncio.sleep(0.01)
    return number


async def how_many():
    return len(inside)


async def open_gate():
    gate.set()


def copies():
    try:
        while True:
            fy.progress("Copying")
            time.sleep(0.01)
    finally:
        fy.progress("Tidying up")
        (fy.dirs.data / "tidy.txt").write_text("yes")


async def copies_soon():
    try:
        while True:
            fy.progress(0.5, "Copying")
            await asyncio.sleep(0.01)
    finally:
        (fy.dirs.data / "tidy.txt").write_text("yes")


def so_far():
    done = 0
    try:
        while True:
            done += 1
            fy.progress("Copying")
            time.sleep(0.01)
    except fy.Stopped:
        return {"copied": done > 0}


def deaf():
    fy.progress("Started")
    time.sleep(60)


def wrong_part():
    fy.progress(40)


async def in_a_helper():
    def helper():
        return fy.progress(0.5, "From a helper")

    return await asyncio.to_thread(helper)


async def call(method, arg):
    return {"told": fy.progress("Nobody asked")}


def unload(reason):
    (fy.dirs.data / "unloaded.txt").write_text(
        "after" if (fy.dirs.data / "tidy.txt").exists() else "before"
    )
