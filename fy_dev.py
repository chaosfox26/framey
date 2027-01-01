import asyncio
import ipaddress
import json
import os
import re
import struct
import sys

IN_CLOSE_WRITE = 0x8
IN_MOVED_TO = 0x80
IN_CREATE = 0x100
IN_DELETE = 0x200
IN_DELETE_SELF = 0x400
IN_MOVE_SELF = 0x800
IN_Q_OVERFLOW = 0x4000
IN_IGNORED = 0x8000
IN_ISDIR = 0x40000000
IN_NONBLOCK = 0o4000
IN_CLOEXEC = 0o2000000
WATCH_MASK = IN_CLOSE_WRITE | IN_MOVED_TO | IN_CREATE | IN_DELETE | IN_DELETE_SELF | IN_MOVE_SELF
HEADER = struct.Struct("iIII")
READ_MAX = 8192
SKIP_PREFIX = (".stage-", ".old-", ".git")
SKIP_SUFFIX = (".swp", "~")
PID = re.compile(r"[a-z0-9_-]{1,32}\Z")
TARGET_ID = re.compile(r"[A-Za-z0-9._-]{1,64}\Z")
MAX_ACTIVE = 8
ENTRIES_MAX = 2000
TARGETS_MAX = 32
JSON_MAX = 1048576
PROC_MAX = 1048576
ADDRESSES_MAX = 16
CDP_PORT = 8080
TIMEOUT = 3.0
RELOAD_TIMEOUT = 30.0
MAIN_MARK = "vrOverlayKey=valve.steam.gamepadui.main"
BAR_END = "vrOverlayKey=valve.steam.gamepadui.bar"
HINT = "From a PC run: ssh -L {port}:127.0.0.1:{port} steamos@<headset>, then open http://127.0.0.1:{port} in a Chromium based browser. Opening a browser inside the headset is not verified."


class DevError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message[:300]


def _nan(name):
    raise ValueError(name)


def ignored(name):
    return name.startswith(SKIP_PREFIX) or name == "__pycache__" or name.endswith(SKIP_SUFFIX)


def walk(root, max_dirs, max_files=0):
    dirs, files, cut, todo = [], {}, False, [root]
    while todo:
        top = todo.pop()
        dirs.append(top)
        try:
            with os.scandir(top) as it:
                for seen, e in enumerate(it):
                    if seen >= ENTRIES_MAX:
                        cut = True
                        break
                    if ignored(e.name):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if len(dirs) + len(todo) >= max_dirs:
                            cut = True
                        else:
                            todo.append(e.path)
                    elif max_files and e.is_file(follow_symlinks=False):
                        if len(files) >= max_files:
                            cut = True
                        else:
                            st = e.stat(follow_symlinks=False)
                            files[os.path.relpath(e.path, root)] = (st.st_mtime_ns, st.st_size)
        except OSError:
            continue
    return dirs, files, cut


def load_libc():
    if not sys.platform.startswith("linux"):
        return None
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        libc.inotify_init1.argtypes = [ctypes.c_int]
        libc.inotify_init1.restype = ctypes.c_int
        libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libc.inotify_add_watch.restype = ctypes.c_int
        libc.inotify_rm_watch.argtypes = [ctypes.c_int, ctypes.c_int]
        libc.inotify_rm_watch.restype = ctypes.c_int
        return libc
    except (ImportError, OSError, AttributeError, TypeError):
        return None


def dev_prefs(host):
    try:
        dev = (host.settings().get("prefs") or {}).get("dev")
    except Exception:
        dev = None
    return dev if isinstance(dev, dict) else {}


class HotReload:
    def __init__(
        self,
        host,
        reload_one,
        *,
        debounce=0.4,
        ttl=3600,
        inotify=True,
        max_dirs=32,
        max_files=200,
        interval=2.0,
        libc=None,
    ):
        self.host = host
        self.reload_one = reload_one
        self.debounce = debounce
        self.ttl = ttl
        self.interval = interval
        self.max_dirs = max_dirs
        self.max_files = max_files
        self._want_inotify = inotify
        self._libc = libc
        self._fd = None
        self._w = {}
        self._wds = {}
        self._busy = set()
        self.warning = None

    def active(self):
        return sorted(self._w)

    def status(self):
        now = self.host.mono()
        return [
            {
                "id": p,
                "mode": w["mode"],
                "truncated": w["cut"],
                "remaining_s": max(0, int(w["until"] - now)),
                **({"reload_error": w["reload_error"]} if w["reload_error"] else {}),
            }
            for p, w in sorted(self._w.items())
        ]

    def enable(self, pid, ttl=None):
        if not isinstance(pid, str) or not PID.match(pid):
            raise DevError("bad_plugin", "Missing or invalid plugin id")
        if dev_prefs(self.host).get("enabled") is not True:
            raise DevError("dev_off", "Developer mode is off")
        root = self.host.real(pid)
        if root is None or not os.path.isdir(root):
            raise DevError("not_found", "Module folder not found: " + pid)
        self._drop(pid)
        if len(self._w) >= MAX_ACTIVE:
            raise DevError("too_many", "Hot reload is limited to %d modules at once" % MAX_ACTIVE)
        w = {
            "root": str(root),
            "mode": "",
            "cut": False,
            "wds": [],
            "ttl": None,
            "bounce": None,
            "tick": None,
            "task": None,
            "snap": None,
            "until": 0.0,
            "reload_error": None,
        }
        self._w[pid] = w
        if not (self._want_inotify and self._watch(pid, w)):
            self._poll(pid, w)
        self._arm_ttl(pid, w, ttl)
        self._persist()
        return {"mode": w["mode"], "truncated": w["cut"]}

    def disable(self, pid):
        if pid in self._w:
            self._drop(pid)
            self._persist()

    def disable_all(self):
        for pid in list(self._w):
            self._drop(pid)

    def resume(self):
        dev = dev_prefs(self.host)
        until = dev.get("hot_until")
        hot = dev.get("hot")
        if (
            dev.get("enabled") is not True
            or not isinstance(hot, list)
            or isinstance(until, bool)
            or not isinstance(until, (int, float))
            or not -float("inf") < until < float("inf")
        ):
            return []
        left = until - self.host.now()
        if left <= 0:
            return []
        out = []
        for pid in list(hot)[:MAX_ACTIVE]:
            try:
                self.enable(pid, min(left, self.ttl))
                out.append(pid)
            except DevError:
                pass
        return out

    def _persist(self):
        try:
            s = self.host.settings()
            dev = s.setdefault("prefs", {}).setdefault("dev", {})
            dev["hot"] = sorted(self._w)
            dev["hot_until"] = (
                int(self.host.now() + max(w["until"] for w in self._w.values()) - self.host.mono())
                if self._w
                else 0
            )
            self.host.save(s)
            self.warning = None
        except Exception as e:
            self.warning = (
                "Hot-reload choices could not be saved. They may revert after Framey restarts."
            )
            self.host.log("hot reload", "could not save state:", e)

    def _arm_ttl(self, pid, w, ttl=None):
        ttl = self.ttl if ttl is None else ttl
        if w["ttl"] is not None:
            w["ttl"].cancel()
        w["until"] = self.host.mono() + ttl
        w["ttl"] = self.host.loop().call_later(ttl, self._expire, pid)

    def _expire(self, pid):
        w = self._w.get(pid)
        if w is not None:
            w["ttl"] = None
            self.disable(pid)

    def _drop(self, pid):
        w = self._w.pop(pid, None)
        if w is None:
            return
        for key in ("ttl", "bounce", "tick"):
            if w[key] is not None:
                w[key].cancel()
        self._unwatch(w)

    def _unwatch(self, w):
        for wd in w["wds"]:
            self._wds.pop(wd, None)
            try:
                self._libc.inotify_rm_watch(self._fd, wd)
            except Exception:
                pass
        w["wds"] = []
        if self._fd is not None and not self._wds:
            self._close_fd()

    def _close_fd(self):
        fd, self._fd = self._fd, None
        try:
            self.host.loop().remove_reader(fd)
        except Exception:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    def _open_fd(self):
        if self._fd is not None:
            return True
        libc = self._libc or load_libc()
        if libc is None:
            return False
        try:
            fd = libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
            if fd < 0:
                return False
        except Exception:
            return False
        try:
            self.host.loop().add_reader(fd, self._read)
        except Exception:
            os.close(fd)
            return False
        self._libc, self._fd = libc, fd
        return True

    def _add_dir(self, pid, w, path):
        if any(owner == pid and watched == path for owner, watched in self._wds.values()):
            return True
        try:
            wd = self._libc.inotify_add_watch(self._fd, os.fsencode(path), WATCH_MASK)
        except Exception:
            return False
        if wd < 0:
            return False
        if wd not in self._wds:
            self._wds[wd] = (pid, path)
            w["wds"].append(wd)
        return True

    def _watch(self, pid, w):
        if not self._open_fd():
            return False
        dirs, _, cut = walk(w["root"], self.max_dirs)
        if not all(self._add_dir(pid, w, d) for d in dirs):
            self._unwatch(w)
            return False
        w["mode"], w["cut"] = "inotify", cut
        return True

    def _read(self):
        try:
            buf = os.read(self._fd, READ_MAX)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as e:
            self.host.log("hot reload", "read failed:", e)
            self.disable_all()
            return
        off, hit = 0, set()
        while off + HEADER.size <= len(buf):
            wd, mask, _, n = HEADER.unpack_from(buf, off)
            raw = buf[off + HEADER.size : off + HEADER.size + n]
            off += HEADER.size + n
            if mask & IN_Q_OVERFLOW:
                hit.update(self._w)
                continue
            owner = self._wds.get(wd)
            if owner is None:
                continue
            pid, base = owner
            w = self._w.get(pid)
            if w is None:
                continue
            if mask & (IN_IGNORED | IN_DELETE_SELF | IN_MOVE_SELF):
                self._unwatch(w)
                self._poll(pid, w)
                if mask & (IN_DELETE_SELF | IN_MOVE_SELF):
                    hit.add(pid)
                continue
            name = raw.split(b"\0", 1)[0].decode("utf-8", "replace")
            if not name or ignored(name):
                continue
            if mask & IN_ISDIR and mask & (IN_CREATE | IN_MOVED_TO):
                room = self.max_dirs - len(w["wds"])
                if room > 0:
                    dirs, _, cut = walk(os.path.join(base, name), room)
                    w["cut"] = w["cut"] or cut
                    for path in dirs:
                        if not self._add_dir(pid, w, path):
                            w["cut"] = True
                else:
                    w["cut"] = True
            hit.add(pid)
        for pid in hit:
            self._changed(pid)

    def _poll(self, pid, w):
        w["mode"] = "mtime"
        _, w["snap"], w["cut"] = walk(w["root"], self.max_dirs, self.max_files)
        w["tick"] = self.host.loop().call_later(self.interval, self._tick, pid)

    def _tick(self, pid):
        w = self._w.get(pid)
        if w is None:
            return
        if dev_prefs(self.host).get("enabled") is not True:
            self.disable_all()
            return
        _, snap, w["cut"] = walk(w["root"], self.max_dirs, self.max_files)
        if snap != w["snap"]:
            w["snap"] = snap
            self._changed(pid)
        w["tick"] = self.host.loop().call_later(self.interval, self._tick, pid)

    def _changed(self, pid):
        w = self._w.get(pid)
        if w is None:
            return
        if dev_prefs(self.host).get("enabled") is not True:
            self.disable_all()
            return
        self._arm_ttl(pid, w)
        if w["bounce"] is not None:
            w["bounce"].cancel()
        w["bounce"] = self.host.loop().call_later(self.debounce, self._fire, pid)

    def _fire(self, pid):
        w = self._w.get(pid)
        if w is None:
            return
        loop = self.host.loop()
        if dev_prefs(self.host).get("enabled") is not True:
            self.disable_all()
            return
        if pid in self._busy or self._changing_plugins().locked():
            w["bounce"] = loop.call_later(self.debounce, self._fire, pid)
            return
        w["bounce"] = None
        self._persist()
        self._busy.add(pid)
        w["task"] = loop.create_task(self._reload(pid, w))

    def _changing_plugins(self):
        self.host.LOCK = getattr(self.host, "LOCK", None) or asyncio.Lock()
        return self.host.LOCK

    async def _reload(self, pid, w):
        try:
            async with self._changing_plugins():
                if self._w.get(pid) is w:
                    result = await asyncio.wait_for(self.reload_one(pid), RELOAD_TIMEOUT)
                    if isinstance(result, dict) and result.get("error"):
                        raise DevError("reload_failed", str(result["error"]))
                    w["reload_error"] = None
        except asyncio.TimeoutError:
            w["reload_error"] = "Reload took too long. Check the module status before trying again."
            self.host.log("hot reload", pid, "timed out after", RELOAD_TIMEOUT, "seconds")
        except Exception as e:
            w["reload_error"] = "The module could not be reloaded. Check its status and try again."
            self.host.log("hot reload", pid, "failed:", e)
        finally:
            self._busy.discard(pid)
            if self._w.get(pid) is w:
                w["task"] = None


def get(host):
    hot = getattr(host, "hot", None)
    if hot is None:
        hot = host.hot = HotReload(host, host.reload_one)
    return hot


def shutdown(host):
    hot = getattr(host, "hot", None)
    if hot is not None:
        hot.disable_all()


def decode_address(text):
    raw = bytes.fromhex(text)
    if len(raw) == 4:
        return ipaddress.IPv4Address(raw[::-1])
    if len(raw) == 16:
        return ipaddress.IPv6Address(b"".join(raw[i : i + 4][::-1] for i in range(0, 16, 4)))
    raise ValueError("address length")


def is_loopback(ip):
    mapped = getattr(ip, "ipv4_mapped", None)
    return ip.is_loopback or bool(mapped and mapped.is_loopback)


def listeners(text, port):
    found = []
    for line in str(text).splitlines()[1:]:
        parts = line.split()
        if len(parts) < 4 or parts[3] != "0A":
            continue
        try:
            host_hex, port_hex = parts[1].rsplit(":", 1)
            if int(port_hex, 16) == port:
                found.append(decode_address(host_hex))
        except ValueError:
            continue
    return found


def remote_exposure(text_tcp, text_tcp6, port=CDP_PORT):
    found = listeners(text_tcp, port) + listeners(text_tcp6, port)
    names = sorted(
        {"[%s]:%d" % (ip, port) if ip.version == 6 else "%s:%d" % (ip, port) for ip in found}
    )
    if not found:
        state = "closed"
    elif all(is_loopback(ip) for ip in found):
        state = "loopback"
    else:
        state = "exposed"
    return {"state": state, "addresses": names[:ADDRESSES_MAX]}


def exposure_now(base="/proc/net", port=CDP_PORT):
    texts = []
    complete = True
    for name in ("tcp", "tcp6"):
        try:
            with open(base + "/" + name, "r", encoding="ascii", errors="replace") as f:
                text = f.read(PROC_MAX + 1)
                complete = complete and len(text) <= PROC_MAX
                texts.append(text[:PROC_MAX])
        except OSError:
            texts.append(None)
            complete = False
    if texts == [None, None]:
        return {"state": "unknown", "addresses": []}
    out = remote_exposure(texts[0] or "", texts[1] or "", port)
    if not complete and out["state"] != "exposed":
        out["state"] = "unknown"
    return out


async def fetch_json(port):
    r, w = await asyncio.open_connection("127.0.0.1", port)
    try:
        w.write(
            (
                "GET /json HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nConnection: close\r\n\r\n" % port
            ).encode()
        )
        await w.drain()
        raw = b""
        while len(raw) <= JSON_MAX:
            chunk = await r.read(65536)
            if not chunk:
                break
            raw += chunk
    finally:
        w.close()
    head, sep, body = raw.partition(b"\r\n\r\n")
    first = head.split(b"\r\n", 1)[0].split()
    if (
        not sep
        or len(raw) > JSON_MAX
        or len(first) < 2
        or first[0] not in (b"HTTP/1.0", b"HTTP/1.1")
        or first[1] != b"200"
    ):
        raise ValueError("reply")
    try:
        items = json.loads(body.decode("utf-8"), parse_constant=_nan)
    except RecursionError:
        raise ValueError("reply") from None
    if not isinstance(items, list):
        raise ValueError("reply")
    return items


def steam_facts(host):
    try:
        steam = host.use("fy_platform")
        key = steam.OVERLAY_KEY + "="
        return steam.DEBUG_PORT, (key + steam.MAIN_OVERLAY, key + steam.BAR_OVERLAY)
    except Exception:
        return CDP_PORT, (MAIN_MARK, BAR_END)


def target_name(url, table, marks=(MAIN_MARK, BAR_END)):
    if marks[0] in url:
        return "main"
    if url.endswith(marks[1]):
        return "bar"
    for name, part in table.items():
        if isinstance(part, str) and part and part in url:
            return str(name)[:24]
    return ""


def list_targets(items, port, table, marks=(MAIN_MARK, BAR_END)):
    out = []
    for t in items[:TARGETS_MAX] if isinstance(items, list) else []:
        tid = t.get("id") if isinstance(t, dict) else None
        if not isinstance(tid, str) or not TARGET_ID.match(tid):
            continue
        url = t.get("url") if isinstance(t.get("url"), str) else ""
        title = t.get("title") if isinstance(t.get("title"), str) else ""
        out.append(
            {
                "name": target_name(url, table, marks),
                "title": title[:120],
                "url": url[:300],
                "inspector": "http://127.0.0.1:%d/devtools/inspector.html?ws=127.0.0.1:%d/devtools/page/%s"
                % (port, port, tid),
            }
        )
    return out


async def devtools_info(host, arg=None, *, port=None):
    usual, marks = steam_facts(host)
    port = port or usual
    out = {
        "available": False,
        "port": port,
        "targets": [],
        "error": None,
        "hint": HINT.format(port=port),
    }
    table = dev_prefs(host).get("targets")
    try:
        items = await asyncio.wait_for(fetch_json(port), TIMEOUT)
        out["targets"] = list_targets(items, port, table if isinstance(table, dict) else {}, marks)
        out["available"] = True
    except asyncio.TimeoutError:
        out["error"] = "Port %d did not answer within %g s." % (port, TIMEOUT)
    except ConnectionRefusedError:
        out["error"] = (
            "Nothing is listening on port %d. Steam's debugger is closed or Steam is not running."
            % port
        )
    except ValueError:
        out["error"] = "Port %d answered, but not with a list of debug targets." % port
    except OSError as e:
        out["error"] = ("Could not reach port %d: %s" % (port, e.strerror or type(e).__name__))[
            :300
        ]
    return out


def status(host):
    hot = getattr(host, "hot", None)
    inspector = getattr(host, "MODS", {}).get("fy_inspector")
    return {
        "enabled": dev_prefs(host).get("enabled") is True,
        "hot": hot.status() if hot is not None else [],
        "exposure": exposure_now(port=steam_facts(host)[0]),
        "inspector": bool(inspector and inspector.is_on(host)),
        "warning": (
            hot.warning
            or next(
                (
                    "Hot reload failed for " + p + ". " + w["reload_error"]
                    for p, w in sorted(hot._w.items())
                    if w["reload_error"]
                ),
                None,
            )
        )
        if hot is not None
        else None,
    }


async def dev_status(host, arg=None):
    return status(host)


async def dev_set(host, arg):
    a = arg if isinstance(arg, dict) else {}
    pid, on = a.get("id"), a.get("hot")
    if (
        not isinstance(on, bool)
        or not (pid is None or isinstance(pid, str))
        or (on and pid is None)
    ):
        return {"error": "Expected {id, hot: true|false}", "code": "bad_arg"}
    try:
        if on:
            get(host).enable(pid)
        else:
            hot = getattr(host, "hot", None)
            if hot is not None:
                for p in [pid] if pid is not None else hot.active():
                    hot.disable(p)
    except DevError as e:
        return {"error": e.message, "code": e.code}
    return status(host)


METHODS = {"dev_set": dev_set, "dev_status": dev_status, "devtools_info": devtools_info}
