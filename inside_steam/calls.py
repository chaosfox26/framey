"""Answers what plugins in Steam's page ask of Framey, and passes on what their helpers tell.

A message names no plugin, only the key that this service made for one opening of a room. What a key may ask for is
decided by fy_access.py, the same gate as for Framey's window. The other end is room-api.js."""

import asyncio
import json
import os

# Of what a plugin may ask Framey itself in its window (SCOPED in fy_access.py), what a room needs.
OFFERED = frozenset(
    "fetch open_url steam_notify steam_news steam_open files_choose headset_state headset_listen headset_heard work".split()
)
AT_ONCE = 64


class Calls:
    def __init__(self, host, say, script=None):
        """`say(pid, text)`: puts one message on the line to that plugin's room. It does not wait for the page.
        `script(pid, wants)`: a plugin's own code for one of Steam's windows, see window_scripts.py."""
        self.host, self._say, self._script = host, say, script
        self._keys = {}  # key -> plugin
        self._running = {}  # key -> the questions that are being answered

    def open(self, pid):
        """A new key for this plugin. An older one is worth nothing from now on."""
        self.close(pid)
        key = os.urandom(16).hex()
        self._keys[key], self._running[key] = pid, set()
        return key

    def close(self, pid=None):
        for key in [key for key, it in self._keys.items() if pid in (None, it)]:
            # What is being answered goes on, because a plugin that leaves saves something first. Nobody hears of it.
            del self._keys[key], self._running[key]

    def hear(self, text):
        """One message from Steam's page, from whoever sent it there."""
        try:
            if len(text) > self.host.payload_max(text):
                return
            asked = json.loads(text)
            key, number = asked["k"], asked["n"]
            pid, running = self._keys[key], self._running[key]
            if type(number) is not int or number < 1:
                return
        except (ValueError, LookupError, TypeError, RecursionError):
            return
        if len(running) >= AT_ONCE:
            self._reply(
                pid, number, {"error": "This plugin waits for too many answers", "code": "busy"}
            )
            return
        task = asyncio.ensure_future(self._answer(pid, asked))
        running.add(task)

        def done(it):
            running.discard(it)
            if not it.cancelled() and self._keys.get(key) == pid:
                self._reply(pid, number, it.result())

        task.add_done_callback(done)

    def tell(self, pid, name, payload):
        """An event of the plugin's helper."""
        if pid in self._keys.values():
            self._say(pid, json.dumps({"event": name, "payload": payload}))

    def _reply(self, pid, number, out):
        self._say(pid, json.dumps({"n": number, "out": out}))

    async def _answer(self, pid, asked):
        host = self.host
        try:
            request = {"t": self._token(pid), "arg": asked.get("a")}
            if "core" in asked:
                allowed, arg = host.authorize({**request, "method": asked["core"]})
                if not allowed or asked["core"] not in OFFERED:
                    return host.NOAUTH
                out = await host.core(asked["core"], arg)
            elif isinstance(asked.get("w"), dict) and self._script and host.enabled(pid):
                out = await self._script(pid, asked["w"])
            elif host.backend_ok({**request, "plugin": pid}):
                out = await host.backend(pid, asked.get("m"), asked.get("a"))
            else:
                return host.NOAUTH
            json.dumps(out)
            return out
        except Exception as problem:
            code = getattr(problem, "code", None)
            return {
                "error": str(problem) or "failed",
                **({"code": code} if isinstance(code, str) else {}),
            }

    def _token(self, pid):
        """What Framey's window has for this plugin. While that window has not been open, nobody has made one."""
        found = next((token for token, owner in self.host.TOKS.items() if owner == pid), None)
        return found or self.host.new_tok(pid)
