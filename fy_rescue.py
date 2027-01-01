"""The repair card: when Framey's window cannot open, say why in Steam and offer the way back.

It shares no code with the modules it stands in for, so any one of them may be missing.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import pathlib
import re
import urllib.parse

CARD = "fy-rescue.js"
PAGE = "vrOverlayKey=valve.steam.gamepadui.main"
REDRAW = 5
PATIENCE = 90
# Before a version is replaced: so many looks at its file, so many seconds apart.
LOOKS, BETWEEN = 3, 1
SAYS = re.compile(r'\bT\(\s*"([^"]+)"')
BUTTONS = {
    "loader_update": ("loader_update", {"repair": True, "confirm": True}),
    "loader_roll": ("loader_roll", None),
    "loader_first": ("loader_roll", "first"),
    "start_plain": ("start_plain", True),
}
# These answer an error of Steam's. fy_steam_error knows which plugin it named; the page never says it.
ABOUT_STEAM = {"steam_again", "suspect_off", "suspect_remove", "suspect_update", "suspect_search"}
# Done and Later: they put the card away in every window. They change nothing else, so they wait for nothing.
AWAY = {"card_done", "card_later"}
# Only a Framey that runs has plugins to do without. The card can turn them off, never on.
WHILE_RUNNING = {"start_plain", *ABOUT_STEAM, *AWAY}


def source(host):
    """The card's own file. One that is cut short or overwritten would draw nothing, so say so here."""
    text = (pathlib.Path(host.ROOT) / CARD).read_text().strip().rstrip(";")
    if "\0" in text or not text.endswith("})"):
        raise ValueError(CARD + " is damaged")
    return text


def readable(host):
    """Can there be a card at all?"""
    try:
        return bool(source(host))
    except (OSError, ValueError):
        return False


def expression(host, **options):
    """The script that draws, updates or closes the card."""
    return "%s(%s)" % (source(host), json.dumps(options))


def known(host, texts):
    """{text: the same in the chosen language}. Empty for English, and when a part that knows the others is damaged."""
    try:
        return host.spoken_all(texts)
    except Exception:  # The card is there for the time when anything may be missing.
        return {}


def in_language(host, text):
    return known(host, [text]).get(text, text)


def problem(names):
    return "Its window cannot open because this part of it is damaged: %s." % ", ".join(names)


def partly(names):
    return "Its Settings page cannot work because this part is damaged: %s." % ", ".join(names)


def trusted_input(host):
    """Which presses count. Read here, because the part that reads settings may be the damaged one."""
    try:
        mode = json.loads((host.CONF.parent / "loader.json").read_text())["trusted_input"]
    except (OSError, ValueError, LookupError, TypeError, RecursionError):
        mode = None
    return mode if mode in ("off", "require") else "auto"


def show(host, text, token, plain=False, doubt=False, steam=None):
    """plain: offer to start without plugins. doubt: nothing is damaged, a plugin may be in the way.
    steam: what fy_steam_error adds when Steam shows an error of its own."""
    first = host.first()
    title = [steam["title"]] if steam else []
    words = known(host, [text, *title, *SAYS.findall(source(host))])
    if title:
        steam = {**steam, "title": words.pop(title[0], title[0])}
    card = {
        "problem": words.pop(text, text),
        "token": token,
        "previous": host.kept_works(),
        "first": first.VERSION if first else "",
        "trusted": trusted_input(host),
        "plain": plain,
        "doubt": doubt,
        **({"steam": steam} if steam else {}),
        **({"words": words} if words else {}),
    }
    # The page may read the mark, which says whether a card is the same one. It does not give the token away.
    mark = hashlib.sha256(json.dumps(card, sort_keys=True).encode()).hexdigest()[:16]
    return expression(host, mark=mark, **card)


def outcome(reply):
    """What the card says when a button did not end in a restart."""
    text = reply.get("error") if isinstance(reply, dict) else None
    return text or "Nothing was changed."


def draw(host, status=None):
    """The card for a Framey that runs. Damage is named first. Its key opens BUTTONS and nothing else."""
    if status:
        return expression(host, status=in_language(host, status))
    host.CARD_TOKEN = host.CARD_TOKEN or os.urandom(16).hex()
    doubt = host.use("fy_doubt")
    plain = bool(doubt and doubt.could_help(host))
    part = host.use("fy_steam_error") if not host.CARD else None
    steam = part.card(host) if part else None
    return show(host, host.CARD or host.DOUBT, host.CARD_TOKEN, plain, not host.CARD, steam)


def steam_owned_by_us(address):
    """Another user's program must not be able to pose as Steam on this port."""
    want = "0100007F:%04X" % address[1]
    with open("/proc/net/tcp") as f:
        rows = [r.split() for r in f.readlines()[1:]]
    owners = [int(r[7]) for r in rows if len(r) > 7 and r[1] == want and r[3] == "0A"]
    return bool(owners) and all(u == os.getuid() for u in owners)


class Steam:
    """The smallest connection to one Steam page that can draw the card and hear its buttons."""

    def __init__(self, reader, writer):
        self.reader, self.writer, self.count = reader, writer, 0

    @classmethod
    async def connect(cls, address):
        if address[0] != "127.0.0.1" or not steam_owned_by_us(address):
            raise OSError("Steam's page port is not owned by this user")
        head, reader, writer = await cls.ask(address, "/json", "")
        try:
            size = next(
                int(line.split(b":")[1])
                for line in head.split(b"\r\n")
                if line.lower().startswith(b"content-length:")
            )
            pages = json.loads(await asyncio.wait_for(reader.readexactly(size), 5))
        finally:
            writer.close()
        page = next((p for p in pages if PAGE in urllib.parse.unquote(p.get("url", ""))), None)
        if page is None:
            raise LookupError("Steam's main page is not ready")
        path = urllib.parse.urlsplit(page["webSocketDebuggerUrl"]).path
        key = base64.b64encode(os.urandom(16)).decode()
        head, reader, writer = await cls.ask(
            address,
            path,
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n" % key,
        )
        if b" 101 " not in head.split(b"\r\n")[0]:
            writer.close()
            raise ConnectionError("Steam refused the connection")
        return cls(reader, writer)

    @staticmethod
    async def ask(address, path, headers):
        reader, writer = await asyncio.wait_for(asyncio.open_connection(*address), 5)
        writer.write(
            ("GET %s HTTP/1.1\r\nHost: %s:%d\r\n%s\r\n" % (path, *address, headers)).encode()
        )
        return await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5), reader, writer

    async def send(self, method, **params):
        self.count += 1
        data = json.dumps({"id": self.count, "method": method, "params": params}).encode()
        size, mask = len(data), os.urandom(4)
        length = bytes([0x80 | size]) if size < 126 else b"\xfe" + size.to_bytes(2, "big")
        self.writer.write(
            b"\x81" + length + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        )
        await asyncio.wait_for(self.writer.drain(), 5)

    async def receive(self):
        """One text message, or nothing for the frames the card does not need."""
        first, size = await self.reader.readexactly(2)
        if size > 125:
            size = int.from_bytes(await self.reader.readexactly(2 if size == 126 else 8), "big")
        if size > 1 << 20:
            raise ConnectionError("Steam sent too much at once")
        data = await self.reader.readexactly(size)
        if first & 15 == 8:
            raise ConnectionError("Steam closed the page")
        return data if first == 0x81 else b""


def allowed(call, token, running=False):
    """The button behind this request, if the card itself sent it."""
    method, key = call.get("method"), call.get("t")
    ours = (
        isinstance(key, str) and bool(token) and hmac.compare_digest(key.encode(), token.encode())
    )
    known = method in {*BUTTONS, *ABOUT_STEAM, *AWAY} and (running or method not in WHILE_RUNNING)
    return method if ours and known else None


def pressed(message, token):
    """The same for a raw message from Steam."""
    try:
        event = json.loads(message or b"{}")
        if event.get("method") != "Runtime.bindingCalled":
            return None
        return allowed(json.loads(event["params"]["payload"]), token)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


async def act(host, button):
    method, arg = BUTTONS[button]
    return await getattr(host, method)(arg)


async def ask_framey(host, method):
    if method not in ABOUT_STEAM:
        return await host.core(*BUTTONS[method])
    part = None if host.CARD else host.use("fy_steam_error")
    return await part.act(host, method) if part else {"said": ""}


async def put_away(host, method):
    doubt = None if host.CARD else host.use("fy_doubt")  # Damage stays on the other page's card.
    try:
        if doubt:
            await doubt.put_away(host, method == "card_done")
    except Exception as e:
        host.log("repair card:", str(e) or type(e).__name__)


async def damaged(path, no_script, looks=1):
    """Is this file missing, or no script? Every look must say so, and find the same. no_script(text) asks the page.
    Raises when nobody can tell: the disk or the page does not answer, or something is changing the file."""
    seen = set()
    for look in range(looks):
        await asyncio.sleep(BETWEEN if look else 0)
        try:
            data = await asyncio.to_thread(path.read_bytes)
            text = data.decode()
        except UnicodeDecodeError:
            text = ""
        except FileNotFoundError:
            if not path.parent.is_dir():
                raise  # Framey's whole folder is on its way to another place.
            data, text = b"", ""
        if text.strip() and not await no_script(text):
            return False
        seen.add(hashlib.sha256(data).digest())
    if len(seen) > 1:
        raise OSError(path.name + " is being changed")
    return True


async def go_back(host, first, no_script):
    """The file that Framey's whole window needs seems lost. As at a start with a damaged module, the copy from before
    takes its place by itself, if it works. A person's own working copy is never replaced.

    "back": Framey starts again. "whole": nothing is wrong with the file. "damaged": the card has to say so.
    The newer copy is deleted on the way, so the file is looked at right before, and again after each wait."""
    here, end = host.ROOT / first, host.mono() + PATIENCE
    if not await damaged(here, no_script, LOOKS):
        return "whole"
    if host.own_work(host.ROOT.resolve()) or not host.kept_works() or "repairing" in host.NOTED:
        return "damaged"
    if await damaged(host.sib(".bak") / first, no_script):
        host.log("the previous version is damaged too")
        return "damaged"
    host.NOTED.add("repairing")
    try:
        notes = farewell(host)
        # Not asked while others work: Framey would wait for them, and they may bring a whole file meanwhile.
        while True:
            if not await damaged(here, no_script):
                return "whole"
            busy = any(it and it.locked() for it in (host.LOCK, host.UPDATING))
            if not busy or host.mono() >= end:
                break
            await asyncio.sleep(0.5)
        host.log("Framey's window is damaged, so Framey goes back to its previous version")
        reply = await rolled(host)
        if not reply.get("restart"):
            host.log("the previous version could not be put back:", outcome(reply))
            return "damaged"
        for note in notes:
            tried(host, note)
        try:
            await host.before_restart()
            host.restart()
        except Exception as e:
            host.RESTART_AT = None
            host.log("the previous version is back, but Framey could not restart:", repr(e))
        return "back"
    finally:
        host.NOTED.discard("repairing")


async def rolled(host):
    try:
        return await ask_framey(host, "loader_roll")
    except Exception as e:
        return {"error": str(e) or type(e).__name__}


def farewell(host):
    """What the person is to find when the older Framey runs, which knows nothing of all this. Made ready before, while
    this version's own words are still there."""

    def page():
        minute, kept = host.use("fy_first_minute"), host.read(host.sib(".bak") / ".version", 64)
        files = minute.before_page(host, kept)
        return lambda: minute.leave_page(host, minute.BEFORE, files)

    notes = tried(host, page), tried(host, lambda: host.upd().record.not_again)
    return [note for note in notes if note]


def tried(host, step):
    """Any part may be missing here, and going back matters more than speaking of it."""
    try:
        return step()
    except Exception as e:
        host.log("nothing is said about going back:", str(e) or type(e).__name__)


async def carry_out(host, method):
    """Do what a button says. Other work is waited for, not reported as busy."""
    end = host.mono() + PATIENCE
    while (reply := await ask_framey(host, method)) == host.BUSY and host.mono() < end:
        await asyncio.sleep(0.5)
    if reply.get("restart"):
        await host.before_restart()
        host.restart()
    return reply


async def answer(host, call):
    """A button was pressed while Framey runs."""
    shown = host.CARD or host.DOUBT  # The key ends with its card.
    method = allowed(call, host.CARD_TOKEN, running=True) if shown else None
    if method in AWAY:
        return await put_away(host, method)
    if not method or "repairing" in host.NOTED:
        return
    host.NOTED.add("repairing")
    try:
        reply = await carry_out(host, method)
        if reply.get("restart"):
            return
        if said := reply.get("said", outcome(reply)):
            await host.draw_card(status=said)
    except Exception as e:
        host.RESTART_AT = None  # Framey goes on, so other presses may change things again.
        host.log("repair card:", str(e) or type(e).__name__)
        await host.draw_card(status="That did not finish: %s" % (str(e) or type(e).__name__))
    finally:
        host.NOTED.discard("repairing")


async def serve(host, names):
    """Keep the card on one page. True once Framey's files were replaced."""
    steam, token = await Steam.connect(host.CDP), os.urandom(16).hex()
    listening, drawn = None, 0.0
    try:
        await steam.send("Runtime.addBinding", name="fyCall")
        while True:
            if host.mono() - drawn >= REDRAW:
                drawn = host.mono()
                await steam.send("Runtime.evaluate", expression=show(host, problem(names), token))
            listening = listening or asyncio.ensure_future(steam.receive())
            await asyncio.wait((listening,), timeout=REDRAW)
            if not listening.done():
                continue
            method, listening = pressed(listening.result(), token), None
            if not method:
                continue
            reply = await act(host, method)
            if reply.get("restart"):
                return True
            await steam.send("Runtime.evaluate", expression=draw(host, outcome(reply)))
    finally:
        if listening:
            listening.cancel()
        steam.writer.close()


async def run(host, names):
    """Show the card until Framey is repaired. Steam may start later or reload its page."""
    last = None
    while True:
        try:
            if await serve(host, names):
                return
        except Exception as e:
            if repr(e) != last:
                last = repr(e)
                host.log("repair card:", last)
        await asyncio.sleep(REDRAW)


async def run_until(host, names, stop):
    """The same, but it ends when Framey is to stop. If the card itself fails, it ends too."""
    waits = [asyncio.ensure_future(work) for work in (stop.wait(), run(host, names))]
    await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    for wait in waits:
        wait.cancel()
