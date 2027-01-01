"""One connection to the bus on which the system's own services talk (D-Bus): reads their news, changes nothing.

SteamOS has helper programs and Python packages for this. None is used, because an update can take them away and each
would cost a process or some MB. The bus itself has spoken this language unchanged since 2006.

Front door: Bus(heard, lost), then open, owner, listen, call and close. `heard(sender, path, member, values)` is called
for each piece of news, `lost(why)` once when the bus goes away or sends something that cannot be read.
"""

import asyncio
import itertools
import os
import socket
import struct

USUAL = "/run/dbus/system_bus_socket"
BUS = "org.freedesktop.DBus"
PROPERTIES = BUS + ".Properties"
LIMIT = 5  # seconds for each answer
MOST = 1 << 20  # Bytes of one message. What Framey asks for has a few hundred.
DEEP = 16  # So many lists may lie in each other.
CALL, ANSWER, ERROR, NEWS = 1, 2, 3, 4
NOT_STARTED_FOR_US = 2  # A service that does not run is not started only because Framey asks.
PATH, INTERFACE, MEMBER, REPLY_TO, TO, SENDER, FORM, FILES = 1, 2, 3, 5, 6, 7, 8, 9
NUMBERS = {
    "y": "B",
    "b": "I",
    "n": "h",
    "q": "H",
    "i": "i",
    "u": "I",
    "x": "q",
    "t": "Q",
    "d": "d",
    "h": "I",
}


class Refused(Exception):
    """The bus or a service answered with an error."""


class _Reader:
    """Reads values out of one message. Whatever does not fit is a ValueError."""

    def __init__(self, data, order, at=0):
        self.data, self.order, self.at = data, order, at

    def number(self, form):
        size = struct.calcsize(form)
        self.at += -self.at % size
        if self.at + size > len(self.data):
            raise ValueError("cut off")
        (value,) = struct.unpack_from(self.order + form, self.data, self.at)
        self.at += size
        return value

    def text(self, form="I"):
        size = self.number(form)
        raw = self.data[self.at : self.at + size]
        self.at += size + 1
        if self.at > len(self.data):
            raise ValueError("cut off")
        return raw.decode()

    def value(self, form, deep=0):
        kind = form[0]
        if deep > DEEP:
            raise ValueError("too deep")
        if kind in NUMBERS:
            found = self.number(NUMBERS[kind])
            return bool(found) if kind == "b" else found
        if kind in "so":
            return self.text()
        if kind == "g":
            return self.text("B")
        if kind == "v":
            inner = self.text("B")
            if len(list(_split(inner))) != 1:
                raise ValueError("a value of several")
            return self.value(inner, deep + 1)
        if kind == "a":
            return self._list(form[1:], deep + 1)
        self.at += -self.at % 8
        return [self.value(one, deep + 1) for one in _split(form[1:-1])]

    def _list(self, form, deep):
        size = self.number("I")
        self.at += -self.at % (8 if form[0] in "({xtd" else 1)
        end, found = self.at + size, []
        if end > len(self.data):
            raise ValueError("cut off")
        while self.at < end:
            before = self.at
            found.append(self.value(form, deep))
            if self.at == before:
                raise ValueError("a list of nothing")
        return dict(found) if form[0] == "{" else found


def _split(forms):
    """The single types in a signature: "sa{sv}u" is "s", "a{sv}" and "u"."""
    at = 0
    while at < len(forms):
        start = at
        while forms[at : at + 1] == "a":
            at += 1
        if forms[at : at + 1] in ("(", "{"):
            deep = 0
            for at in range(at, len(forms)):
                deep += (forms[at] in "({") - (forms[at] in ")}")
                if not deep:
                    break
            if deep or at - start < 2:
                raise ValueError("an open bracket")
        elif forms[at : at + 1] not in (*NUMBERS, "s", "o", "g", "v"):
            raise ValueError("an unknown type")
        at += 1
        yield forms[start:at]


def _pad(data, size):
    return data + bytes(-len(data) % size)


def _words(words):
    body = b""
    for word in words:
        raw = word.encode()
        body = _pad(body, 4) + struct.pack("<I", len(raw)) + raw + b"\0"
    return body


def question(number, to, path, interface, member, words):
    """A call as bytes. All that Framey ever says there is made of words."""
    head = b""
    for code, form, word in (
        (PATH, b"o", path),
        (INTERFACE, b"s", interface),
        (MEMBER, b"s", member),
        (TO, b"s", to),
    ):
        head = _pad(head, 8) + bytes((code, 1)) + form + b"\0" + _words([word])
    if words:
        head = _pad(head, 8) + bytes((FORM, 1)) + b"g\0" + bytes([len(words)])
        head += b"s" * len(words) + b"\0"
    body = _words(words)
    start = struct.pack(
        "<BBBBIII", ord("l"), CALL, NOT_STARTED_FOR_US, 1, len(body), number, len(head)
    )
    return _pad(start + head, 8) + body


def size_of(data):
    """How long the message is that begins here, or None while too little of it has come."""
    if len(data) < 16:
        return None
    if data[0] not in b"lB" or data[3] != 1:
        raise ValueError("no message")
    order = "<" if data[0] == ord("l") else ">"
    body, _, head = struct.unpack_from(order + "III", data, 4)
    whole = 16 + head + -head % 8 + body
    if whole > MOST:
        raise ValueError("too long")
    return whole


def read(data):
    """(kind, {field: value}, [values]) of one whole message."""
    order = "<" if data[0] == ord("l") else ">"
    reader = _Reader(data, order, 12)
    head = {}
    for code, value in reader.value("a(yv)"):
        head[code] = value
    reader.at += -reader.at % 8
    body = _Reader(data[reader.at :], order)
    form = head.get(FORM, "")
    return data[1], head, [body.value(one) for one in _split(form)]


def address():
    """Where the bus is: the usual place, or the one this variable names, as every program for this bus has it."""
    named = os.environ.get("DBUS_SYSTEM_BUS_ADDRESS", "")
    return named[10:].split(",")[0] if named.startswith("unix:path=") else USUAL


class Bus:
    def __init__(self, heard, lost):
        self._heard, self._lost, self.limit = heard, lost, LIMIT
        self._numbers, self._waiting = itertools.count(1), {}
        self._sock, self._data, self._files, self._rules = None, b"", [], set()

    async def open(self, address):
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.setblocking(False)
        try:
            await asyncio.wait_for(self._greet(address), self.limit)
            asyncio.get_running_loop().add_reader(self._sock, self._come)
            await self.call(BUS, "/org/freedesktop/DBus", BUS, "Hello")
        except BaseException:
            self.close()
            raise

    async def _greet(self, address):
        loop, sock = asyncio.get_running_loop(), self._sock
        await loop.sock_connect(sock, address)
        who = str(os.getuid()).encode().hex().encode()
        for say, hope in (
            (b"\0AUTH EXTERNAL " + who, b"OK "),
            (b"NEGOTIATE_UNIX_FD", b"AGREE_UNIX_FD"),
        ):
            await loop.sock_sendall(sock, say + b"\r\n")
            said = b""
            while not said.endswith(b"\r\n"):
                more = await loop.sock_recv(sock, 512)
                said += more
                if not more or len(said) > 4096:
                    raise ConnectionError("no greeting")
            if not said.startswith(hope):
                raise ConnectionError("not let in")
        await loop.sock_sendall(sock, b"BEGIN\r\n")

    @property
    def gone(self):
        return self._sock is None

    def close(self):
        sock, self._sock = self._sock, None
        if sock is None:
            return
        asyncio.get_running_loop().remove_reader(sock)
        sock.close()
        for number in self._files:
            os.close(number)
        self._files.clear()
        waiting, self._waiting = self._waiting, {}
        for answer in waiting.values():
            if not answer.done():
                answer.set_exception(ConnectionError("the bus is gone"))
                answer.exception()

    async def call(self, to, path, interface, member, *words):
        """The values of the answer. Raises Refused, ConnectionError or asyncio.TimeoutError."""
        return (await self._ask(to, path, interface, member, words))[0]

    async def call_for_file(self, to, path, interface, member, *words):
        """The number of the open file that comes with the answer. Whoever gets it closes it."""
        files = (await self._ask(to, path, interface, member, words))[1]
        for extra in files[1:]:
            os.close(extra)
        if not files:
            raise Refused("no file")
        return files[0]

    async def _ask(self, to, path, interface, member, words):
        if self._sock is None:
            raise ConnectionError("the bus is gone")
        loop, number = asyncio.get_running_loop(), next(self._numbers)
        answer = self._waiting[number] = loop.create_future()
        try:
            await loop.sock_sendall(
                self._sock, question(number, to, path, interface, member, words)
            )
            return await asyncio.wait_for(answer, self.limit)
        except BaseException:
            # The answer can come in the same moment in which the waiting ends. Nobody else would close its files, and
            # one of them can be the lock that holds the headset's sleep back.
            if answer.done() and not answer.cancelled() and not answer.exception():
                for number in answer.result()[1]:
                    os.close(number)
            raise
        finally:
            self._waiting.pop(number, None)

    async def owner(self, name):
        """The bus's own number for the program behind this name, or None while there is none."""
        try:
            return (await self.call(BUS, "/org/freedesktop/DBus", BUS, "GetNameOwner", name))[0]
        except Refused:
            return None

    async def listen(self, **rule):
        """Asking for the same twice is no second question: the bus allows only so many."""
        text = ",".join("%s='%s'" % pair for pair in {"type": "signal", **rule}.items())
        if text not in self._rules:
            await self.call(BUS, "/org/freedesktop/DBus", BUS, "AddMatch", text)
            self._rules.add(text)

    async def get(self, name, path, interface, what):
        return (await self.call(name, path, PROPERTIES, "Get", interface, what))[0]

    def _come(self):
        try:
            room = socket.CMSG_SPACE(16 * struct.calcsize("i"))
            data, extra, *_ = self._sock.recvmsg(65536, room, socket.MSG_CMSG_CLOEXEC)
            for level, kind, raw in extra:
                if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                    whole = len(raw) - len(raw) % 4
                    self._files += struct.unpack("%di" % (whole // 4), raw[:whole])
            if not data:
                raise ConnectionError("the bus has ended")
            self._data += data
            while self._sock and (size := size_of(self._data)) and len(self._data) >= size:
                one, self._data = self._data[:size], self._data[size:]
                self._take(*read(one))
        except (BlockingIOError, InterruptedError):
            return
        except Exception as error:  # Rubbish. Where the next message begins is then not known.
            self.close()
            self._lost(error)

    def _take(self, kind, head, values):
        count = head.get(FILES, 0)
        files, self._files = self._files[:count], self._files[count:]
        answer = self._waiting.get(head.get(REPLY_TO)) if kind in (ANSWER, ERROR) else None
        if answer is not None and not answer.done():
            if kind == ANSWER:
                return answer.set_result((values, files))
            answer.set_exception(Refused(str(values[0]) if values else "refused"))
        for number in files:
            os.close(number)
        if kind == NEWS:
            self._heard(head.get(SENDER), head.get(PATH), head.get(MEMBER), values)
