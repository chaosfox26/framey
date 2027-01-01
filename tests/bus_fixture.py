"""A made-up system bus for the tests: the real language of D-Bus over a real socket, with made-up services behind it.

It writes and reads the messages by itself, not with Framey's reader, so that a mistake there is not repeated here.
"""

import asyncio
import contextlib
import os
import socket
import struct
import time

LOGIN = "org.freedesktop.login1"
UPOWER = "org.freedesktop.UPower"
NETWORK = "org.freedesktop.NetworkManager"
OWNERS = {LOGIN: ":1.2", UPOWER: ":1.3", NETWORK: ":1.4"}


def pad(data, size):
    return data + bytes(-len(data) % size)


def text(word):
    return struct.pack("<I", len(word.encode())) + word.encode() + b"\0"


def value(form, it):
    if form == "s":
        return text(it)
    return struct.pack("<" + {"b": "I", "u": "I", "d": "d", "h": "I"}[form], it)


SIZES = {"s": 4, "b": 4, "u": 4, "d": 8, "h": 4}


def variant(at, form, it):
    """`at`: how many bytes stand before it, because a value begins at a round place."""
    head = bytes((1,)) + form.encode() + b"\0"
    gap = bytes(-(at + 3) % SIZES[form])
    return head + gap + value(form, it)


def changed(interface, facts):
    """The body of PropertiesChanged: {name: (form, value)}"""
    body = pad(text(interface), 4)
    inner = b""
    start = len(body) + 4
    start += -start % 8
    for name, (form, it) in facts.items():
        inner += bytes(-(start + len(inner)) % 8)
        inner += text(name)
        inner += variant(start + len(inner), form, it)
    body = pad(body + struct.pack("<I", len(inner)), 8) + inner
    return "sa{sv}as", pad(body, 4) + struct.pack("<I", 0)


def message(kind, number, body=b"", form="", **head):
    codes = {"path": (1, "o"), "interface": (2, "s"), "member": (3, "s"), "reply": (5, "u")}
    codes |= {"to": (6, "s"), "sender": (7, "s"), "files": (9, "u")}
    fields = b""
    for name, it in head.items():
        code, one = codes[name]
        fields = pad(fields, 8) + bytes((code, 1)) + one.encode() + b"\0"
        fields += text(it) if one in "so" else struct.pack("<I", it)
    if form:
        fields = pad(fields, 8) + b"\x08\x01g\0" + bytes([len(form)]) + form.encode() + b"\0"
    start = struct.pack("<BBBBIII", ord("l"), kind, 1, 1, len(body), number, len(fields))
    return pad(start + fields, 8) + body


def words_of(data):
    """The member and the words of a question, found without knowing the rest of it."""
    body, number, head = struct.unpack_from("<III", data, 4)
    fields, at, end = {}, 16, 16 + head
    while at < end:
        at += -at % 8
        code, form = data[at], chr(data[at + 2])
        at += 4
        if form == "g":
            size = data[at]
            fields[code] = data[at + 1 : at + 1 + size].decode()
            at += size + 2
        else:
            (size,) = struct.unpack_from("<I", data, at)
            fields[code] = data[at + 4 : at + 4 + size].decode()
            at += size + 5
    at, words = 16 + head + -head % 8, []
    while at < len(data):
        at += -at % 4
        (size,) = struct.unpack_from("<I", data, at)
        words.append(data[at + 4 : at + 4 + size].decode())
        at += size + 5
    return number, data[2], fields, words


class MadeUpBus:
    """`facts` holds what the services answer; `locks` the ends of the delay locks that are still held.

    `refuse`, `mute` and `empty` hold names of questions or services: a no, no answer at all, or one without a value."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "bus")
        self.facts = {
            "PreparingForSleep": ("b", 0),
            "OnBattery": ("b", 1),
            "Percentage": ("d", 71.4),
            "State": ("u", 70),
        }
        self.owners = dict(OWNERS)
        self.lines, self.rules, self.asked, self.locks = [], [], [], []
        self.listeners = set()  # The lines that have asked for news
        self.refuse, self.mute, self.empty = set(), set(), set()
        self.silent, self.opened, self.blocks = False, 0, 0
        self.server = None

    async def start(self):
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        self.server.listen(8)
        self.server.setblocking(False)
        self.task = asyncio.ensure_future(self._take())

    async def end(self):
        self.task.cancel()
        for line, task in self.lines:
            task.cancel()
            line.close()
        self.lines.clear()
        self.listeners.clear()
        self.rules.clear()
        self.server.close()
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.path)

    async def _take(self):
        loop = asyncio.get_running_loop()
        while True:
            line, _ = await loop.sock_accept(self.server)
            line.setblocking(False)
            self.opened += 1
            self.lines.append((line, asyncio.ensure_future(self._serve(line))))

    async def _serve(self, line):
        loop, data = asyncio.get_running_loop(), b""
        while b"BEGIN\r\n" not in data:
            more = await loop.sock_recv(line, 4096)
            if not more:
                return
            data += more
            if self.silent:
                continue
            if data.endswith(b"\r\n") and b"AUTH" in data and b"FD" not in data:
                await loop.sock_sendall(line, b"OK 0123\r\n")
            elif data.endswith(b"FD\r\n"):
                await loop.sock_sendall(line, b"AGREE_UNIX_FD\r\n")
        data = data.split(b"BEGIN\r\n", 1)[1]
        while True:
            while len(data) >= 16:
                body, _, head = struct.unpack_from("<III", data, 4)
                size = 16 + head + -head % 8 + body
                if len(data) < size:
                    break
                await self._answer(line, *words_of(data[:size]))
                data = data[size:]
            more = await loop.sock_recv(line, 4096)
            if not more:
                self.lines = [one for one in self.lines if one[0] is not line]
                self.listeners.discard(line)
                return line.close()
            data += more

    async def _answer(self, line, number, flags, fields, words):
        member, to = fields[3], fields[6]
        self.asked.append((member, *words))
        assert flags & 2, "a service would be started only for this"
        if self.silent or {member, to} & self.mute:
            return
        loop = asyncio.get_running_loop()
        about = {"reply": number, "sender": self.owners.get(to, "org.freedesktop.DBus")}
        if {member, to} & self.empty:
            return await loop.sock_sendall(line, message(2, 9, **about))
        if {member, to} & self.refuse:
            return await loop.sock_sendall(line, message(3, 9, text("no"), "s", **about))
        if member == "GetNameOwner":
            owner = self.owners.get(words[0])
            if owner is None:
                return await loop.sock_sendall(line, message(3, 9, text("none"), "s", **about))
            return await loop.sock_sendall(line, message(2, 9, text(owner), "s", **about))
        if member == "Get":
            answer = message(2, 9, variant(0, *self.facts[words[1]]), "v", **about)
            return await loop.sock_sendall(line, answer)
        if member == "Inhibit":
            mine, theirs = os.pipe()
            self.locks.append(mine)
            answer = message(2, 9, struct.pack("<I", 0), "h", files=1, **about)
            try:
                socket.send_fds(line, [answer], [theirs])
            finally:  # Framey may have closed its line just now. Then nobody has this lock.
                os.close(theirs)
            return time.sleep(self.blocks)  # Meanwhile Framey is busy, too: it is the same loop.
        if member == "AddMatch":
            self.rules.append(words[0])
            self.listeners.add(line)
        await loop.sock_sendall(line, message(2, 9, text(":1.99"), "s", **about))

    async def send(self, raw):
        """Only to those that asked for news. One that is still being greeted would take it for a part of that."""
        for line in list(self.listeners):
            try:
                await asyncio.get_running_loop().sock_sendall(line, raw)
            except ConnectionError:  # Framey has just closed it, which is no trouble for a bus.
                self.listeners.discard(line)

    async def news(self, name, path, member, form, body, sender=None):
        head = {"path": path, "interface": "made.up", "member": member}
        head["sender"] = sender or self.owners[name]
        await self.send(message(4, 7, body, form, **head))

    async def sleep(self, on, sender=None):
        self.facts["PreparingForSleep"] = ("b", int(on))
        path = "/org/freedesktop/login1"
        await self.news(LOGIN, path, "PrepareForSleep", "b", value("b", int(on)), sender)

    async def power(self, **facts):
        for name, it in facts.items():
            form = self.facts[name][0]
            self.facts[name] = form, it
            path, interface = "/org/freedesktop/UPower", UPOWER
            if name == "Percentage":
                path, interface = path + "/devices/DisplayDevice", interface + ".Device"
            form, body = changed(interface, {"UpdateTime": ("u", 5), name: (form, it)})
            await self.news(UPOWER, path, "PropertiesChanged", form, body)

    async def network(self, state):
        self.facts["State"] = ("u", state)
        path = "/org/freedesktop/NetworkManager"
        await self.news(NETWORK, path, "StateChanged", "u", value("u", state))

    async def new_owner(self, name, owner):
        self.owners[name] = owner
        if not owner:
            del self.owners[name]  # It ended.
        body = pad(pad(text(name), 4) + text(":1.2"), 4) + text(owner)
        about = {"path": "/org/freedesktop/DBus", "interface": "org.freedesktop.DBus"}
        about |= {"member": "NameOwnerChanged", "sender": "org.freedesktop.DBus"}
        await self.send(message(4, 7, body, "sss", **about))

    def held(self):
        """How many locks nobody has let go of yet."""
        count = 0
        for mine in self.locks:
            os.set_blocking(mine, False)
            try:
                count += os.read(mine, 1) != b""
            except BlockingIOError:
                count += 1
        return count

    def close_locks(self):
        for mine in self.locks:
            os.close(mine)
        self.locks.clear()
