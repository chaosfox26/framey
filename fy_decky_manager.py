"""Switches the installed Decky runtime on and off, and keeps its saved state.

fy_decky_runtime is the front door, and fy_decky_rules holds the checks both sides share.
A plugin's helper loads only the rules, so nothing here costs memory in a plugin.
"""

import asyncio
import contextlib
import importlib.util
import inspect
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import threading
import weakref

import fy_decky_rules as rules
import fy_decky_runtime


async def _await(value):
    return await value if inspect.isawaitable(value) else value


def _in_words(problem):
    """The reason a download failed. A missing file means there is no release yet."""
    status = getattr(problem, "code", None)
    if type(status) is not int:
        why = str(getattr(problem, "reason", None) or problem) or type(problem).__name__
    elif status == 404:
        return rules.RuntimeError("not_published")
    else:
        why = "GitHub answered %d" % status
    return rules.RuntimeError(
        "download_failed", "Decky support could not be downloaded: %s. Try again later." % why
    )


class Handle:
    def __init__(self, manager, record, entry, namespace):
        self._owner = weakref.ref(manager)
        self._nonce = manager.nonce
        self.generation = manager.data["generation"]
        self.record, self.version, self.root = (
            dict(record),
            record["version"],
            manager.revision(record),
        )
        self.entry, self.namespace = entry, namespace


class Manager:
    def __init__(self, host):
        self._host = weakref.ref(host)
        self.path = Path(host.CONF).parent / "decky-runtime.json"
        self.base = Path(host.HOME) / ".local/share/framey/runtimes/decky"
        self.nonce = os.urandom(16).hex()
        # `lock` covers a switch and is short. `installing` is held for a whole enable or
        # update, download included, so nothing that switches off may ever wait for it.
        self.lock, self.installing, self.handle = asyncio.Lock(), asyncio.Lock(), None
        self.answers, self.requests = set(), []
        self.calls = set()
        self.enabled, self.error, self.blocked = False, None, False
        try:
            self.check_place()
            self.data = rules.read_state(self.path)
        except (OSError, rules.RuntimeError) as error:
            self.data, self.blocked = rules.empty_state(), True
            self.error = self.detail(error)
        self.persisted_enabled = self.data["enabled"]
        self.phase = "error" if self.error else ("disabled" if self.present() else "absent")

    def host(self):
        host = self._host()
        rules.need(host is not None, "host_closed")
        return host

    @staticmethod
    def detail(error):
        return dict(
            code=getattr(error, "code", "runtime_error"),
            message=(str(error) or type(error).__name__)[:300],
        )

    def revision(self, record):
        return self.base / "versions" / record["archive_sha256"]

    def present(self):
        record = self.data["installed"]
        return bool(
            record and self.revision(record).is_dir() and not self.revision(record).is_symlink()
        )

    def usable(self, record):
        try:
            self.verify(record)
            return True
        except (OSError, rules.RuntimeError):
            return False

    def verify(self, record, root=None):
        """Read and check every file. Only for installing and switching on, not for each call."""
        host = self.host()
        rules.verify_revision(
            root or self.revision(record),
            record["manifest_sha256"],
            platform=host.PLATFORM,
            core_api=host.API_GENERATION,
            reread=True,
        )

    def snapshot(self):
        return dict(
            installed=self.present(),
            enabled=self.enabled,
            requested_enabled=self.persisted_enabled,
            # On, but not loaded, because no Decky plugin needs it. Turning it on again wakes it.
            resting=self.persisted_enabled and not self.enabled and self.phase == "disabled",
            version=self.data["installed"]["version"] if self.data["installed"] else None,
            previous_version=self.data["previous"]["version"] if self.data["previous"] else None,
            generation=self.data["generation"],
            phase=self.phase,
            error=dict(self.error) if self.error else None,
        )

    def check_place(self):
        rules.owned_folder(Path(self.host().HOME))
        for parent in reversed((self.path.parent, *self.path.parent.parents)):
            if os.path.lexists(parent):
                rules.need(stat.S_ISDIR(parent.lstat().st_mode), "state_parent_alias")

    def begin_again(self):
        """Somebody turns Decky support on although its file was damaged: put that aside and begin empty."""
        try:
            self.check_place()
            # An alias or an unreadable file stays as it is.
            rules.read_file(self.path, rules.STATE_MAX)
            try:
                data = rules.read_state(self.path)
            except rules.RuntimeError:
                os.replace(self.path, self.path.with_name(self.path.name + ".damaged"))
                data = rules.empty_state()
        except (OSError, rules.RuntimeError):
            return
        self.data, self.blocked, self.error = data, False, None

    def save(self):
        rules.need(not self.blocked, "state_unreadable")
        rules.owned_folder(self.path.parent, create=True)
        if os.path.lexists(self.path):
            rules.read_file(
                self.path, rules.STATE_MAX
            )  # Never replace an alias/nonregular state file.
        raw = rules.to_json(self.data)
        rules.need(len(raw) <= rules.STATE_MAX, "state_size")
        fd, temporary = tempfile.mkstemp(prefix=".decky-runtime-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            self.persisted_enabled = self.data["enabled"]
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def fence(self, *, persist_off):
        """Retire whatever is running or downloading, at once."""
        self.enabled = False
        for answer in self.answers:
            if not answer.done():
                answer.set_exception(rules.RuntimeError("stale_generation"))
        self.data["generation"] += 1
        rules.need(self.data["generation"] < 2**53 - 1, "generation_exhausted")
        if persist_off:
            self.data["enabled"] = False
        self.save()

    def check(self, generation):
        rules.need(generation == self.data["generation"], "stale_generation")

    async def fetch(self, url, limit):
        """Download in a thread of its own. fence() ends the wait; the request ends by itself."""
        host, loop = self.host(), asyncio.get_running_loop()
        self.requests = [thread for thread in self.requests if thread.is_alive()]
        rules.need(len(self.requests) < 2, "download_busy")
        answer = loop.create_future()

        def settle(raw, error):
            if answer.done():
                return
            if error:
                answer.set_exception(error)
            else:
                answer.set_result(raw)

        def request():
            raw = error = None
            try:
                raw = host.fetch(url, {"User-Agent": "Framey"}, rules.HOSTS, limit)
            except Exception as problem:
                error = _in_words(problem)
            with contextlib.suppress(RuntimeError):  # Framey has already stopped.
                loop.call_soon_threadsafe(settle, raw, error)

        # Not to_thread: Python waits for those threads before it lets Framey exit.
        thread = threading.Thread(target=request, name="decky-download", daemon=True)
        self.requests.append(thread)
        self.answers.add(answer)
        try:
            thread.start()
            raw = await answer
        finally:
            self.answers.discard(answer)
        rules.need(type(raw) is bytes and len(raw) <= limit, "download_size")
        return raw

    def erase(self, path):
        rules.need(
            path.parent == self.base / "versions" or path.parent == self.base, "owned_removal_path"
        )
        if not os.path.lexists(path):
            return
        rules.need(not path.is_symlink() and path.is_dir(), "removal_alias")
        for folder, names, leaves in os.walk(path, followlinks=False):
            os.chmod(folder, 0o700)
            for name in names + leaves:
                child = Path(folder) / name
                rules.need(not child.is_symlink(), "removal_alias")
        shutil.rmtree(path)

    def clear_stages(self):
        """Remove half-made copies that a power cut left behind."""
        for path in self.base.glob(".stage-*"):
            self.erase(path)

    async def latest(self):
        raw = await self.fetch(rules.METADATA_URL, rules.MANIFEST_MAX)
        return fy_decky_runtime.download_part().release(raw, self.host().API_GENERATION)

    async def obtain(self, release, record, generation):
        self.check(generation)
        raw = await self.fetch(release["archive"]["url"], rules.ARCHIVE_MAX)
        self.check(generation)
        fy_decky_runtime.download_part().install(self, raw, release, record)

    def load(self, record):
        root = self.revision(record)
        self.verify(record)
        namespace = "_framey_decky_runtime_" + self.nonce + "_" + str(self.data["generation"])
        try:
            spec = importlib.util.spec_from_file_location(
                namespace, root / "__init__.py", submodule_search_locations=[str(root)]
            )
            package = importlib.util.module_from_spec(spec)
            sys.modules[namespace] = package
            spec.loader.exec_module(package)
            spec = importlib.util.spec_from_file_location(
                namespace + ".runtime", root / "runtime.py"
            )
            entry = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = entry
            spec.loader.exec_module(entry)
            rules.need(
                type(getattr(entry, "ABI", None)) is int
                and entry.ABI == 1
                and callable(getattr(entry, "frontend_bundle", None))
                and callable(getattr(entry, "shutdown", None)),
                "entry_abi",
            )
            return Handle(self, record, entry, namespace)
        except BaseException:
            self.unload(namespace)
            raise

    @staticmethod
    def unload(namespace):
        for name in list(sys.modules):
            if name == namespace or name.startswith(namespace + "."):
                sys.modules.pop(name, None)

    async def close_owner(self):
        handle = self.handle
        pending = tuple(task for task in self.calls if task is not asyncio.current_task())
        for task in pending:
            task.cancel()
        errors = []
        hook = getattr(self.host(), "decky_runtime_stop", None)
        if hook:
            try:
                await _await(hook())
            except Exception as error:
                errors.append(error)
        if handle:
            try:
                await _await(handle.entry.shutdown(self.host()))
            except Exception as error:
                errors.append(error)
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        if errors:
            raise errors[0]
        if handle:
            self.unload(handle.namespace)
            self.handle = None

    async def activate(self, record, generation):
        """Start one installed revision. On failure the caller must abandon() it."""
        self.check(generation)
        self.handle = self.load(record)
        startup = getattr(self.handle.entry, "startup", None)
        if startup:
            await _await(startup(self.host()))
        self.check(generation)
        self.data["enabled"] = True
        self.save()
        self.enabled, self.phase = True, "enabled"
        hook = getattr(self.host(), "decky_runtime_start", None)
        if hook:
            await _await(hook())
        self.check(generation)

    async def abandon(self):
        if self.handle:
            self.enabled = False
            try:
                await self.close_owner()
            except Exception as cleanup:
                self.error = self.detail(cleanup)

    async def enable(self, *, download):
        if self.blocked and download:
            self.begin_again()
        ticket = generation = self.data["generation"]
        async with self.installing:
            if self.enabled:
                return self.snapshot()
            try:
                rules.need(not self.blocked, "state_unreadable")
                async with self.lock:
                    self.check(ticket)
                    generation = ticket + 1
                    self.fence(persist_off=False)
                    self.phase, self.error = "enabling", None
                record = self.data["installed"]
                if record is None or not (self.usable(record) if download else self.present()):
                    rules.need(download, "runtime_missing")
                    self.phase = "installing"
                    release, record = await self.latest()
                    await self.obtain(release, record, generation)
                async with self.lock:
                    await self.start(record, generation)
            except BaseException as error:
                # A newer disable/remove owns its intent/error; never roll it back.
                if self.data["generation"] == generation:
                    self.enabled, self.phase = False, "error"
                    if download:  # A failed start with Framey keeps the switch for next time.
                        self.data["enabled"] = False
                    self.error = self.error or self.detail(error)
                    try:
                        self.save()
                    except Exception as persist:
                        self.error = self.detail(persist)
                if isinstance(error, asyncio.CancelledError):
                    raise
            return self.snapshot()

    async def start(self, record, generation):
        self.check(generation)
        try:
            if record != self.data["installed"]:
                self.data["previous"], self.data["installed"] = self.data["installed"], record
                self.save()
            await self.activate(record, generation)
        except BaseException:
            await self.abandon()
            raise

    def begin_disable(self, *, remove=False):
        if (
            not remove
            and not self.enabled
            and not self.handle
            and self.phase in ("absent", "disabled")
            and not self.data["enabled"]
        ):
            return True, None
        persistence_error = None
        try:
            self.fence(persist_off=True)
            self.phase, self.error = ("removing" if remove else "disabling"), None
        except Exception as error:
            self.enabled, self.phase, self.error = False, "error", self.detail(error)
            persistence_error = error
        return False, persistence_error

    async def disable(self, *, remove=False, preparation=None):
        done, persistence_error = (
            preparation if preparation is not None else self.begin_disable(remove=remove)
        )
        if done:
            return self.snapshot()
        async with self.lock:
            try:
                # Even failed durable intent must not leave active services running.
                await self.close_owner()
                if persistence_error is not None:
                    raise persistence_error
                if remove:
                    if self.base.exists():
                        rules.owned_folder(self.base)
                        versions = self.base / "versions"
                        if versions.exists():
                            rules.owned_folder(versions)
                            for path in versions.iterdir():
                                self.erase(path)
                        self.clear_stages()
                    self.data["installed"] = self.data["previous"] = None
                    self.save()
                self.phase = "disabled" if self.present() else "absent"
            except Exception as error:
                self.phase, self.error = "error", self.detail(error)
            return self.snapshot()

    async def shutdown(self):
        if not self.enabled and not self.handle and not self.installing.locked():
            return
        try:
            self.fence(persist_off=False)
            async with self.lock:
                await self.close_owner()
            self.phase = "disabled" if self.present() else "absent"
        except Exception as error:
            self.enabled, self.phase, self.error = False, "error", self.detail(error)
