"""One attached Steam page: load Framey into it, check it is still there, and relay its calls."""

import asyncio
import json
import os
import re

REPLY = "function(g,i,v){return this.reply(g,i,v)}"
BIND = "function(i,t,m){return this.bind(i,t,m)}"
RUN = "function(p){return this(p)}"
NO_BAR = "Its button in Steam's bar could not load."
LEFT_OUT = "Part of its window is missing or damaged and was left out: %s."
DISPOSE = "function(p){return this.dispose(p)}"
WIPE = "document.querySelectorAll('[data-fy]').forEach(e=>e.remove());delete window.Framey"
WIPE_BAR = (
    "window.FYBar&&window.FYBar.dispose&&window.FYBar.dispose();window.FYObs&&window.FYObs.disconnect();"
    "document.querySelectorAll('[data-fy]').forEach(e=>e.remove());delete window.FYBar;delete window.FYObs"
)
WIPES = {"main": WIPE, "bar": WIPE_BAR, "panel": WIPE}


def clear_events(host):
    """This window is new and missed nothing. Plugins that run inside Steam go on, so theirs stay."""
    host.supervisor.events.clear(keep=host.use("fy_surface").inside_steam(host))


def cleanup_request(host, req):
    arg = req.get("arg")
    if req.get("plugin") != "_core" or req.get("id") != 0 or not isinstance(arg, dict):
        return False
    if req.get("method") == "decky_code_revoke":
        return (
            set(arg) == {"pid", "token"}
            and host.ok_id(arg["pid"])
            and isinstance(arg["token"], str)
            and bool(re.fullmatch(r"[0-9a-f]{64}", arg["token"]))
        )
    return (
        req.get("method") == "resource"
        and isinstance(arg.get("revoke"), str)
        and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", arg["revoke"]))
        and set(arg) <= {"pid", "revoke"}
    )


async def session(host, name, tab, code, probe_expr, marker=None):
    # Reserve before the first await. Injection teardown cannot certify that
    # third-party code restored Steam's globals, so exclusion lasts this process.
    target = tab.get("id")
    if isinstance(target, str) and target:
        host.STEAM_SURFACE_TARGETS.add(target)
    host.steam_revoke_targets()
    return await host._surface_session(name, tab, code, probe_expr, marker)


def way_out(host, name, event, *args):
    """Tell the part that counts how often Steam's main page breaks."""
    part = host.use("fy_way_out") if name == "main" else None
    return getattr(part, event)(host, *args) if part else None


def steam_error(host, name, again=False):
    """Let the part that notices an error of Steam's own look at this page, or know that it loaded again."""
    part = host.use("fy_steam_error") if name in host.WIPES and name != "panel" else None
    if part and again:
        part.loaded_again(host, name)
    elif part:
        host.spawn(part.look(host, name))


async def _surface_session(host, name, tab, code, probe_expr, marker=None):
    ws = await host.WS.open(tab["webSocketDebuggerUrl"])
    ids = iter(range(1, 1 << 30))
    pending = {}
    source_tokens = {}
    waiters = {}
    probe = missed = empty = same = 0
    loading = refused = None
    blamed = ""
    probe_world = None
    load_epoch = 0
    held = checking = ours = False  # ours: what Framey put into the page was seen there.
    ui = name == host.ui_name()
    owns_surface = ui or name == "bar"
    todo = []
    iso = boot = mod = mode = None
    object_group = "framey-" + os.urandom(8).hex()

    async def release(*objects):
        for oid in set(x for x in objects if isinstance(x, str)):
            source_tokens.pop(oid, None)
            try:
                await send("Runtime.releaseObject", objectId=oid)
            except Exception:
                pass

    async def matches():
        if marker is None:
            return True
        current = next(
            (
                x
                for x in await host.tabs()
                if (
                    x.get("id") == tab["id"]
                    if isinstance(tab.get("id"), str)
                    else x.get("webSocketDebuggerUrl") == tab.get("webSocketDebuggerUrl")
                )
            ),
            None,
        )
        return current is not None and marker(current.get("url", ""))

    async def send(method, _pid=None, _main=False, **p):
        nonlocal load_epoch
        if method in ("Runtime.evaluate", "Runtime.callFunctionOn"):
            if host.LIVE.get(name) is not send:
                raise ConnectionError("debugger session was replaced")
            if (
                not owns_surface or _main or _pid == "#core" or isinstance(_pid, tuple)
            ) and not await matches():
                ws.close()
                raise ConnectionError("debugger target no longer matches")
        if p.get("expression") in host.WIPES.values():
            load_epoch += 1
            await host.call_core(send, host.DISPOSE, [None])
            if getattr(send, "core", None):
                await send("Runtime.releaseObjectGroup", objectGroup=object_group)
            send.core = None
        if method in ("Runtime.evaluate", "Runtime.callFunctionOn") and (
            _pid == "#core" or isinstance(_pid, tuple)
        ):
            p.setdefault("objectGroup", object_group)
        if iso and iso.on and method == "Runtime.evaluate" and not _main:
            if iso.ctx is None:
                return 0
            p["contextId"] = iso.ctx
        i = next(ids)
        if _pid:
            world = (iso.ctx, getattr(iso, "epoch", None)) if iso and iso.on else None
            pending[i] = (_pid, load_epoch, world)
        await ws.send({"id": i, "method": method, "params": p})
        return i

    async def refuse(why):
        """The window's script did not start. Leave out the files at fault, or say what is wrong."""
        nonlocal checking, refused, blamed
        if checking:
            return  # The search that is running will say which file it is.
        first = host.PANEL_JS[0]  # Every other file needs this one.
        if why != refused:
            refused, blamed = why, first if first in host.absent_parts() else ""
            host.log(name, "panel code did not load:", why, *[blamed] * bool(blamed))
            if not blamed:
                checking, bad = True, []
                try:
                    bad = await unreadable_parts(first)
                except Exception as e:
                    refused = None
                    host.log(name, "could not look for the damaged file:", str(e) or repr(e))
                finally:
                    checking = False
                if first in bad:
                    blamed = first
                elif bad:
                    host.leave_out(bad)
                    await ping()
                    return
        where = blamed + " is missing or damaged. " if blamed else ""
        await host.show_card("Its window could not load: %s%s." % (where, why.rstrip(".")))

    async def unreadable_parts(first):
        """The files this page cannot parse. Only asked once, after the window was refused."""
        world, bad = {"contextId": iso.ctx} if iso and iso.on else {}, []
        absent = host.absent_parts()
        for file in host.wanted_parts():
            if file in absent:
                continue
            if not await matches():
                raise ConnectionError("debugger target no longer matches")
            script = host.parse_check(file)
            reply = await rpc("Runtime.evaluate", expression=script, returnByValue=True, **world)
            if reply.get("exceptionDetails"):
                bad.append(file)
                if file == first:
                    break
        return bad

    async def rpc(method, **p):
        i = next(ids)
        waiters[i] = asyncio.get_running_loop().create_future()
        try:
            await ws.send({"id": i, "method": method, "params": p})
            m = await asyncio.wait_for(waiters[i], mod.STEP if mod else 5)
        finally:
            waiters.pop(i, None)
        if "error" in m:
            raise RuntimeError((m["error"] or {}).get("message") or "cdp error")
        return m.get("result") or {}

    def world_now():
        return (iso.ctx, getattr(iso, "epoch", None)) if iso and iso.on else None

    async def ping():
        nonlocal probe, probe_world
        if held or checking:
            return
        if not await matches():
            ws.close()
            return
        if loading == (load_epoch, world_now()):
            return  # The panel script is still on its way; asking now would load it twice.
        if iso and iso.on and iso.ctx is None and not await iso.renew():
            if iso.dead:
                await fallback("the isolated world could not be renewed")
            return
        probe_world = world_now()
        probe = await send("Runtime.evaluate", expression=probe_expr, returnByValue=True)

    async def legacy():
        if not await matches():
            ws.close()
            return
        await send("Runtime.addBinding", name="fyCall")
        if owns_surface:
            await send("Runtime.evaluate", expression=host.WIPES[name])
        else:
            if name == "main":
                await send("Runtime.evaluate", expression=host.WIPE, _main=True)
            target = getattr(host, "targets", None)
            if target and hasattr(target, "reconcile"):
                await target.reconcile(name)
                if name == "main":
                    await send(
                        "Runtime.evaluate",
                        expression="window.__framey_targets=window.__framey_targets||Object.create(null)",
                        _main=True,
                    )
            else:
                for expression, pid in code():
                    await send("Runtime.evaluate", _pid=pid, expression=expression)
        if ui and host.supervisor:
            clear_events(host)
        await ping()

    async def fallback(why):
        nonlocal held
        if iso.on:
            if mode is True:
                host.log(name, "isolation true: page not injected:", why)
                held = True
                ws.close()
                return
            host.log(name, "isolation off, using the page context:", why)
            await iso.stop(host.WIPES[name])
            await legacy()

    async def setup():
        nonlocal held
        if not await matches():
            held = True
            ws.close()
            return
        held = False
        if iso and await iso.start():
            await send("Runtime.evaluate", expression=host.WIPES[name], _main=True)
            await send("Runtime.evaluate", expression=host.WIPES[name])
            if ui and host.supervisor:
                clear_events(host)
            await ping()
        elif mode is True or iso and iso.held:
            if mode is True:
                host.log(name, "isolation true: page not injected")
            held = True
            ws.close()
        else:
            await legacy()

    async def fail_load(pid, d):
        msg = (
            (d.get("exception", {}).get("description") or d.get("text") or "error")
            if d
            else "not loaded"
        ).split("\n")[0]
        host.log("plugin", pid, "failed:", msg)
        host.mark(pid, "load", msg, place=host.page_place(d))
        await send(
            "Runtime.evaluate",
            expression="Framey.fail(%s,{message:%s})" % (json.dumps(pid), json.dumps(msg)),
        )

    async def plug(manifest, token, source, pid, redraw=True):
        if not host.enabled(pid) or host.TOKS.get(token) != pid:
            return
        old = host.use("fy_old_plugins") if host.for_1_0(manifest) else None
        if old:
            ws.most = old.MESSAGE_MAX + (
                1 << 20
            )  # What is over the limit is then refused in words.
            await host.call_core(send, old.ADMIT, [pid, token, manifest])
            await send("Runtime.evaluate", _pid=pid, expression=old.script(pid, source))
            if redraw and not todo:
                await registered(load_epoch, world_now(), pid)
            return
        await send(
            "Runtime.evaluate",
            _pid=("#src", pid, token, manifest, redraw),
            expression="(function(Framey){" + source + "\n})",
        )

    async def step():
        while todo:
            if todo[0][0] == "Framey.restore()":
                world = (iso.ctx, getattr(iso, "epoch", None)) if iso and iso.on else None
                if any(
                    isinstance(p[0], tuple)
                    and p[0][0] in ("#src", "#bind", "#run")
                    and p[1] == load_epoch
                    and p[2] == world
                    for p in pending.values()
                ):
                    return
            expr, pid = todo.pop(0)
            if isinstance(expr, tuple):
                await plug(*expr, pid)
                continue
            await send(
                "Runtime.evaluate", _pid=pid, expression=expr, _main=isinstance(expr, host.Main)
            )
            if pid == "#core":
                return
        target = getattr(host, "targets", None)
        if name in ("main", "bar") and target and hasattr(target, "reconcile"):
            await target.reconcile(name)
        if ui and not any(
            isinstance(value[0], tuple) and value[1] == load_epoch for value in pending.values()
        ):
            send.ready = True

    def coming(pid):
        """Is this plugin's page on its way into the window as it is now?"""
        if any(p == pid for _, p in todo):
            return True
        here = load_epoch, world_now()
        who = (((p[0][1] if isinstance(p[0], tuple) else p[0]), p[1:]) for p in pending.values())
        return (pid, here) in who

    async def page_ended(pid):
        """Its page has run, or failed. A card that was drawn before then can now say what is true.
        While the window loads, nobody looks yet. A guest has a screen of its own, see fy_guest."""
        if ui and not todo and pid in host.TOKS.values() and not host.guest(pid):
            news = {"id": pid, "fail": host.FAILS.get(pid)}
            await host.notify_page("_core", "page", news)

    async def registered(generation, world, who=None):
        current = (iso.ctx, getattr(iso, "epoch", None)) if iso and iso.on else None
        if generation != load_epoch or world != current:
            return
        if todo:
            if todo[0][0] == "Framey.restore()":
                await step()
        elif who:
            await send(
                "Runtime.evaluate", expression="window.Framey&&Framey.redraw(%s)" % json.dumps(who)
            )

    async def query(function, args=()):
        if host.LIVE.get(name) is not send or not await matches() or not send.core:
            return None
        result = await rpc(
            "Runtime.callFunctionOn",
            objectId=send.core,
            functionDeclaration=function,
            arguments=[{"value": arg} for arg in args],
            returnByValue=True,
        )
        return (result.get("result") or {}).get("value")

    async def evaluate(expression):
        if host.LIVE.get(name) is not send or not await matches():
            raise ConnectionError("Framey surface changed")
        params = {"expression": expression, "returnByValue": True}
        if iso and iso.on:
            if iso.ctx is None:
                raise ConnectionError("Framey surface is reconnecting")
            params["contextId"] = iso.ctx
        return await rpc("Runtime.evaluate", **params)

    async def look(expression):
        """Ask the page itself something small. Only fy_session's own question checks that it is still the same page."""
        if host.LIVE.get(name) is not send:
            raise ConnectionError("Framey surface changed")
        world = {"contextId": iso.ctx} if iso and iso.on else {}
        reply = await rpc("Runtime.evaluate", expression=expression, returnByValue=True, **world)
        return (reply.get("result") or {}).get("value")

    send.target_id = tab.get("id")
    send.look = look
    send.query = query
    send.coming = coming
    send.evaluate = evaluate
    send.close = ws.close
    send.ui = ui
    send.accepting = True
    send.ready = False
    send.ping = ping
    send.main = lambda expression: send("Runtime.evaluate", expression=expression, _main=True)
    send.plugin = plug
    send.core = None
    host.LIVE[name] = send

    def taker(req):
        """Hands the parts of a long answer to the page, which puts them together."""

        async def take(text):
            if not send.accepting or host.LIVE.get(name) is not send:
                raise ConnectionError("the page is gone")
            part = host.use("fy_old_plugins").TAKE_PART
            await host.call_core(send, part, [req.get("gen"), req.get("id"), text])

        return take

    async def handle(req, full):
        if req.get("gen") == "rescue":
            card = host.use("fy_rescue")
            return await card.answer(host, req) if card else None
        arg = None
        try:
            if full:
                raise RuntimeError("busy")
            if not send.accepting and not cleanup_request(host, req):
                return
            if req.get("plugin") == "_core":
                allowed, arg = host.authorize(req)
                if (
                    isinstance(req.get("t"), str)
                    and host.same(req["t"], host.CORE_TOK)
                    and (not ui or name != host.ui_name())
                ):
                    allowed = False
                out = await host.core(req.get("method"), arg) if allowed else host.NOAUTH
            else:
                out = (
                    await host.backend(
                        req.get("plugin"), req.get("method"), req.get("arg"), taker(req)
                    )
                    if ui
                    and name == host.ui_name()
                    and host.LIVE.get(name) is send
                    and host.backend_ok(req)
                    else host.NOAUTH
                )
            json.dumps(out)
        except Exception as e:
            out = {"error": str(e) or "failed"}
            if isinstance(getattr(e, "code", None), str):
                out["code"] = e.code
        i, gen = req.get("id"), req.get("gen")
        if (
            send.accepting
            and host.LIVE.get(name) is send
            and i
            and isinstance(i, int)
            and isinstance(gen, str)
        ):
            try:
                await host.call_core(send, host.REPLY, [gen, i, out])
            except Exception as e:
                host.log("reply failed:", str(e)[:200])
        if req.get("plugin") == "_core" and isinstance(out, dict):
            method = req.get("method")
            if method in ("panel_mode", "panel_launch") and out.get("pending") is True:
                controller = getattr(host, "panel_controller", None)
                if controller is not None:
                    host.spawn(controller.apply_pending())
            if out.get("restart"):
                await host.before_restart()
                try:
                    host.restart()
                except OSError as e:
                    host.RESTART_AT = None
                    host.log("restart failed:", e)
            elif method in host.RELOAD and ("ok" in out or "staged" in out):
                await host.refresh()
            elif method in host.UPDATED:
                await host.after_update(method, arg, out)

    async def ticker():
        nonlocal missed
        while True:
            await asyncio.sleep(5)
            missed += 1
            if missed > 6:
                way_out(host, name, "ended", "silent")
                getattr(ws, "abort", ws.close)()
                return
            try:
                await ping()
                steam_error(host, name)
            except Exception as e:
                host.log(name, "probe failed:", str(e) or type(e).__name__)

    t = None
    try:
        if way_out(host, name, "opened", tab.get("id")):
            # Before Framey clears the page, or the answer would always be no.
            ask = host.use("fy_way_out").SAME
            same = await send("Runtime.evaluate", _main=True, expression=ask, returnByValue=True)
        steam_error(host, name)
        await asyncio.sleep(
            0
        )  # So that it looks before anything of Framey's or a plugin's goes in.
        mode = owns_surface and host.isolation()
        mod = mode and host.use("fy_iso")
        iso = mod.Iso(rpc, host.log) if mod else None
        if iso:
            held = True
            boot = host.spawn(setup())
            boot.add_done_callback(
                lambda f: None if f.cancelled() or not f.exception() else ws.close()
            )
        else:
            await setup()
        if name == "main" and not ui:
            await host.draw_card()
        t = asyncio.create_task(ticker())
        while (raw := await ws.recv()) is not None:
            if iso and iso.on and not mod.wanted(raw):
                continue
            m = host.parse(raw)
            if m.get("id") in waiters:
                missed = 0  # While Framey looks for a broken script, these are the only answers.
                if not waiters[m["id"]].done():
                    waiters[m["id"]].set_result(m)
                continue
            if iso and iso.on:
                iso.event(m)
            if same and m.get("id") == same:
                same = 0
                answer = ((m.get("result") or {}).get("result") or {}).get("value")
                way_out(host, name, "same", answer is True)
                continue
            if m.get("id") == probe:
                if (
                    probe_world is not None
                    and iso
                    and iso.on
                    and probe_world != (iso.ctx, getattr(iso, "epoch", None))
                ):
                    continue
                missed = 0
                v = m.get("result", {}).get("result", {}).get("value")
                if iso and iso.on:
                    if "error" in m:
                        iso.ctx = None
                        if hasattr(iso, "epoch"):
                            iso.epoch += 1
                        continue
                    act = iso.seen(v)
                    if act == "fallback":
                        host.spawn(
                            fallback("the Framey handle was not found in the isolated world")
                        )
                        continue
                    v = "undefined" if act == "inject" else None
                empty = empty + 1 if v == "undefined" else 0
                if v != "undefined":
                    ours = True
                    way_out(host, name, "answered")
                elif send.core if ui else ours:
                    ours = False
                    way_out(host, name, "ended", "reloaded")
                    steam_error(host, name, again=True)
                if name == "bar" and empty > 2 and host.CARD is None:
                    await host.show_card(NO_BAR)
                elif name == "bar" and not empty and host.CARD == NO_BAR:
                    await host.show_card(host.UNREPAIRED)
                if v == "undefined" and not host.stopping:
                    target = getattr(host, "targets", None)
                    if not owns_surface and target and hasattr(target, "reconcile"):
                        await target.reconcile(name)
                        if name == "main":
                            await send(
                                "Runtime.evaluate",
                                expression="window.__framey_targets=window.__framey_targets||Object.create(null)",
                                _main=True,
                            )
                    else:
                        load_epoch += 1
                        todo[:] = [
                            (expression, pid)
                            for expression, pid in code()
                            if not owns_surface or not isinstance(expression, host.Main)
                        ]
                        send.core = None
                        has_core = any(p == "#core" for _, p in todo)
                        loading = (load_epoch, world_now()) if has_core else None
                        await step()
            elif m.get("id") in pending:
                pid, generation, world = pending.pop(m["id"])
                res = m.get("result") or {}
                current_world = world_now()
                result_object = (res.get("result") or {}).get("objectId")
                source_object = api_object = None
                if isinstance(pid, tuple):
                    stage, who = pid[:2]
                    if stage == "#src":
                        token, manifest, redraw = pid[2:]
                    elif stage == "#bind":
                        source_object, redraw = pid[2:]
                    elif stage == "#run":
                        source_object, api_object, redraw = pid[2:]
                if not send.accepting or generation != load_epoch or world != current_world:
                    await release(result_object, source_object, api_object)
                    continue
                if pid == "#core":
                    loading = None
                    send.core = result_object
                    if send.core:
                        refused = None
                        absent = ", ".join(host.absent_parts())
                        if absent:
                            host.log(name, "left out missing or damaged files:", absent)
                        await host.show_card(LEFT_OUT % absent if absent else host.UNREPAIRED)
                        await step()
                        startup = host.use("fy_startup")
                        if startup:
                            host.spawn(startup.name_damaged_parts(host))
                    else:
                        todo.clear()
                        d = res.get("exceptionDetails") or {}
                        why = (d.get("exception") or {}).get("description") or d.get("text")
                        why = (why or "no handle").split("\n")[0]
                        await send("Runtime.evaluate", expression=host.WIPES[name])
                        if not checking:
                            host.spawn(refuse(why))
                    continue
                if isinstance(pid, tuple):
                    admitted_token = token if stage == "#src" else source_tokens.get(source_object)
                    if not host.enabled(who) or host.TOKS.get(admitted_token) != who:
                        await release(result_object, source_object, api_object)
                        await registered(generation, world)
                        continue
                    d = res.get("exceptionDetails")
                    if d or not send.core or (stage != "#run" and not result_object):
                        await fail_load(who, d)
                        await release(result_object, source_object, api_object)
                        await page_ended(who)
                        await registered(generation, world)
                    elif stage == "#src":
                        source_object = result_object
                        source_tokens[source_object] = token
                        await send(
                            "Runtime.callFunctionOn",
                            _pid=("#bind", who, source_object, redraw),
                            objectId=send.core,
                            functionDeclaration=host.BIND,
                            arguments=[
                                {"value": manifest["id"]},
                                {"value": token},
                                {"value": manifest},
                            ],
                        )
                    elif stage == "#bind":
                        api_object = result_object
                        await send(
                            "Runtime.callFunctionOn",
                            _pid=("#run", who, source_object, api_object, redraw),
                            objectId=source_object,
                            functionDeclaration=host.RUN,
                            arguments=[{"objectId": api_object}],
                        )
                    elif stage == "#run":
                        await release(source_object, api_object, result_object)
                        await page_ended(who)
                        await registered(generation, world, who if redraw else None)
                    continue
                d = res.get("exceptionDetails")
                if d:
                    await fail_load(pid, d)
                await page_ended(pid)
            elif m.get("method") == "Runtime.bindingCalled":
                p = m.get("params") or {}
                if p.get("name") != "fyCall":
                    continue
                if (
                    iso
                    and iso.on
                    and (
                        iso.ctx is None
                        or type(p.get("executionContextId")) is not int
                        or p.get("executionContextId") != iso.ctx
                    )
                ):
                    continue
                payload = p.get("payload")
                if isinstance(payload, str) and len(payload) > host.payload_max(payload):
                    head = re.match(
                        r'\{\s*(?:"t"\s*:\s*"[^"\\]{0,256}"\s*,\s*)?"gen"\s*:\s*("(?:[^"\\]|\\.){1,200}")\s*,\s*"id"\s*:\s*(\d{1,12})',
                        payload[:512],
                    )
                    if head:
                        await host.call_core(
                            send,
                            host.REPLY,
                            [json.loads(head[1]), int(head[2]), {"error": "too large"}],
                        )
                    continue
                req = host.request(payload)
                if req:
                    task = asyncio.create_task(handle(req, len(host.TASKS) >= 32))
                    host.TASKS.add(task)
                    task.add_done_callback(host.TASKS.discard)
        way_out(host, name, "ended", "closed")
    except OSError:
        way_out(host, name, "ended", "closed")
        raise
    finally:
        if t:
            t.cancel()
        if boot:
            boot.cancel()
        owns_session = retire_surface(host, name, send)
        try:
            await asyncio.wait_for(send("Runtime.releaseObjectGroup", objectGroup=object_group), 1)
        except Exception:
            pass
        ws.close()
        if owns_session and ui and name == host.ui_name() and not host.stopping:
            controller = getattr(host, "panel_controller", None)
            if controller is not None and controller.mode != "embedded":
                host.spawn(host.panel_session_lost(name))
            else:
                await host.panel(False)


def retire_surface(host, name, sender):
    """Only the owning frontend may retire grants when its session disconnects."""
    if host.LIVE.get(name) is not sender:
        return False
    if getattr(sender, "ui", False) and name == host.ui_name():
        host.invalidate_callers()
    host.LIVE.pop(name, None)
    return True


async def watch(host, name, marker, code, probe_expr):
    try:
        await keep_attached(host, name, marker, code, probe_expr)
    except asyncio.CancelledError:
        if host.stopping:
            way_out(host, name, "ended", "stopped")
        raise


async def keep_attached(host, name, marker, code, probe_expr):
    last = absent = None
    while True:
        try:
            pages = await host.tabs()
            found = [t for t in pages if marker(t.get("url", ""))]
            if found and (name != "panel" or len(found) == 1):
                absent = None
                await host.session(name, found[0], code, probe_expr, marker)
                last = None
            elif found:
                raise LookupError("%d pages match; Framey needs exactly one" % len(found))
            else:
                absent = await host.page_absent(name, pages, absent)
        except Exception as e:
            if repr(e) != last:
                last = repr(e)
                host.log(name, "attach failed:", last)
        await asyncio.sleep(5)
