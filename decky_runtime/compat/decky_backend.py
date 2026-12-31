"""Framey's independently implemented, experimental Decky Python API profile.

Runs trusted original plugin code in its owning Framey worker. This is an API
adapter, not an isolation boundary. Only one backend may own Python's import
and environment context at a time; callers must await stop before replacing it.
"""

import asyncio
import contextvars
import importlib.util
import inspect
import json
import logging
import math
import os
import pwd
import re
import sys
import tempfile
import traceback
import types
from pathlib import Path

try:
    import ssl
except ImportError:
    ssl = None


_active_backend = None
# Does this code run for a call of the page?
_answering = contextvars.ContextVar("answering", default=False)

# Decky allows any event name; Framey's own events carry only plain ones. Other names
# travel inside an envelope, with Framey's size, rate and owner checks unchanged.
_COMPAT_EVENT_WIRE = "decky.compat.event"
_PLAIN_EVENT = re.compile(r"[a-z0-9_.-]{1,40}\Z")

# The words Framey itself looks for in an error to know that memory ran out.
_RAN_OUT = re.compile(r"\bMemoryError\b|can't start new thread|Cannot allocate memory")


def _ran_out(error):
    return bool(_RAN_OUT.search("".join(traceback.format_exception(error))))


def _settings_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Framey settings must contain finite JSON numbers")
    return number


def _settings_constant(value):
    raise ValueError("Framey settings do not support non-finite JSON constants")


class _SettingsStore:
    """Independently authored JSON settings storage confined to owned Framey state."""

    def __init__(self, config, state_roots, name, settings_directory):
        if (
            not isinstance(name, str)
            or not name
            or name in (".", "..")
            or any(character in name for character in ("/", "\\", "\0"))
        ):
            raise ValueError("Framey settings name must be a non-empty filename stem")
        self._state_roots = state_roots
        directory = config if settings_directory is None else Path(settings_directory)
        self.path = str(directory.absolute() / (name + ".json"))
        self.settings = {}
        file = self._file()
        file.parent.mkdir(parents=True, exist_ok=True)
        if file.exists():
            self.read()
        else:
            self.commit()

    def _file(self):
        candidate = Path(self.path)
        resolved = candidate.resolve()
        if candidate.is_symlink() or not any(
            root in resolved.parents for root in self._state_roots
        ):
            raise ValueError(
                "Settings must stay within this plugin's owned Framey state directories"
            )
        return candidate

    def read(self):
        loaded = json.loads(
            self._file().read_text(encoding="utf-8"),
            parse_float=_settings_number,
            parse_constant=_settings_constant,
        )
        if not isinstance(loaded, dict):
            raise ValueError("Framey settings must contain a JSON object")
        self.settings = loaded

    def commit(self):
        if not isinstance(self.settings, dict):
            raise ValueError("Framey settings must contain a JSON object")
        # Encode before opening anything, then replace only a complete flushed file.
        encoded = json.dumps(self.settings, ensure_ascii=False, allow_nan=False, indent=2)
        destination = self._file()
        descriptor, temporary = tempfile.mkstemp(prefix=".framey-settings-", dir=destination.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._file())
        finally:
            if os.path.lexists(temporary):
                os.unlink(temporary)

    def getSetting(self, key, default=None):
        return self.settings.get(key, default)

    def setSetting(self, key, value):
        self.settings[key] = value
        self.commit()


def _is_decky_settings(directory, home):
    """Whether this is exactly Decky's own settings folder, reached without a link or ".."."""
    path = Path(directory)
    wanted = home / "homebrew" / "settings"
    return path == wanted and path.resolve() == home.resolve() / "homebrew" / "settings"


def _settings_module(config, state_roots, home):
    module = types.ModuleType("settings", "Framey's independently implemented settings helper")

    class SettingsManager(_SettingsStore):
        """Framey implementation of the selected public SettingsManager methods."""

        def __init__(self, name, settings_directory=None):
            # Some helpers name Decky's folder themselves. Framey keeps those settings in its own.
            if settings_directory is not None and _is_decky_settings(settings_directory, home):
                settings_directory = None
            super().__init__(config, state_roots, name, settings_directory)

    module.SettingsManager = SettingsManager
    return module


UNLOAD_WAIT = 3  # Seconds that _unload may take before a removal, as at every other stop.


class _LentParts:
    """Finds the Python parts in Framey's folder `parts`, when everybody else has been asked."""

    folder = Path(__file__).with_name("parts")

    @classmethod
    def names(cls):
        return {path.stem for path in cls.folder.iterdir() if not path.name.startswith("_")}

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if path is None and name in cls.names():
            whole = cls.folder / name / "__init__.py"
            file = whole if whole.is_file() else cls.folder / (name + ".py")
            return importlib.util.spec_from_file_location(name, file)
        return None


class _Person:
    """Whose headset it is. Decky tells a plugin about this account also while the plugin runs as administrator.

    account: its name, given only by the part that starts a plugin as administrator. Without one it is the account
    that this program runs as.
    """

    def __init__(self, account=""):
        self.account = account

    def entry(self):
        if self.account:
            return pwd.getpwnam(self.account)
        uid = os.getuid()
        if uid == 0 or uid != os.geteuid():
            raise RuntimeError("Framey identity helpers require an unprivileged normal worker")
        return pwd.getpwuid(uid)

    def user_id(self):
        return self.entry().pw_uid

    def name(self):
        return self.entry().pw_name

    def name_or_nothing(self):
        try:
            return self.name()
        except (KeyError, RuntimeError):  # No account name must not stop a plugin starting.
            return os.environ.get("USER", "")

    def home(self):
        return Path(self.entry().pw_dir) if self.account else Path.home()


def _worker_ssl_context():
    """Return a fresh verified TLS client context using platform trust defaults."""
    if ssl is None:
        raise ImportError("TLS support is unavailable in this Python runtime")
    context = ssl.create_default_context(purpose=ssl.Purpose.SERVER_AUTH)
    native_wrap_bio = context.wrap_bio

    def wrap_bio(incoming, outgoing, server_side=False, server_hostname=None, session=None):
        # The headset's Python 3.14.3 accepts any trusted site's certificate when an
        # in-memory client names no host. Later releases refuse, as wrap_socket does.
        if context.check_hostname and not server_hostname and not server_side:
            raise ValueError("check_hostname requires server_hostname")
        return native_wrap_bio(incoming, outgoing, server_side, server_hostname, session)

    context.wrap_bio = wrap_bio
    return context


def _helpers_module(person=None):
    person = person or _Person()
    module = types.ModuleType("helpers", "Framey compatibility helpers for the person's account")
    module.get_user = person.name
    module.get_user_id = person.user_id
    module.get_ssl_context = _worker_ssl_context
    return module


def _standalone(name):
    """Load a trusted sibling when this bridge is used directly by Framey."""
    path = Path(__file__).with_name(name + ".py")
    module_name = "_framey_owned_" + name
    module = types.ModuleType(module_name)
    module.__file__ = str(path)
    previous = sys.modules.get(module_name)
    sys.modules[module_name] = module
    try:
        exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    finally:
        if previous is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = previous
    return module


class DeckyBackend:
    """Adapt a package's original Plugin class without loading Decky Loader."""

    def __init__(
        self,
        root,
        config,
        data,
        logs,
        logger=None,
        emit=None,
        patch_registry=None,
        flag_rules=None,
        program_started=None,
        account="",
    ):
        # Constructors never import or execute the package.
        self.root = Path(root).resolve()
        self.config = Path(config).resolve()
        self.data = Path(data).resolve()
        self.logs = Path(logs).resolve()
        # On a Deck all plugins share this one. Here each has its own, kept with its data.
        self.decky_home = self.data / "decky-home"
        self._ended = set()  # The hooks that this stop has begun.
        self.logger = logger
        self.emit = emit
        self._program_started = program_started
        # Framey binds the fixed owned modules before any vendor import context.
        self._patch_registry = (
            _standalone("decky_patches") if patch_registry is None else patch_registry
        )
        self._flag_rules = _standalone("decky_flags") if flag_rules is None else flag_rules
        if not all(
            isinstance(owned, types.ModuleType)
            for owned in (self._patch_registry, self._flag_rules)
        ):
            raise TypeError("Framey-owned patch registry and flag rules modules are required")
        self._person = _Person(account)
        self._home = self._person.home()
        self._plugin = None
        self._main_task = None
        self._main_ending = False  # A stop has told _main to end.
        self._main_again = False  # It ran out of memory: the next call starts it once more.
        self._saved_modules = {}
        self._local_names = set()
        self._saved_path = None
        self._saved_env = None
        self._saved_bytecode = None
        self._saved_output = None
        self._saved_starts = None
        self._state = "new"
        self._api_version = 0

    def _record(self):
        """What the import wrote down about this plugin, beside Framey's wrapper; {} without it."""
        try:
            # The package lies in vendor/decky.
            record = json.loads((self.root.parents[1] / "decky-provenance.json").read_bytes())
        except (IndexError, OSError, ValueError):
            return {}
        return record if isinstance(record, dict) else {}

    def _prepare_programs(self, logger):
        """What programs.json asks for the programs that Framey fetched for this plugin."""
        programs, quiet = self._record().get("programs", []), True
        try:
            if programs:
                self._saved_starts = _standalone("program_ends").watch(
                    self.root, programs, logger, self._program_started
                )
            for program in programs:
                os.environ.update(program.get("env", {}))
            quiet = any(program.get("quiet") for program in programs)
        except (AttributeError, KeyError, TypeError, ValueError):
            logger.error("What Framey wrote down about this plugin's programs is damaged")
        if quiet:
            # What it prints would land in the plugin's log, and that can be a login.
            sys.stdout.flush()
            self._saved_output = os.dup(1)
            with open(os.devnull, "wb") as nowhere:
                os.dup2(nowhere.fileno(), 1)

    def _metadata(self):
        if not self.root.is_dir():
            raise ValueError("Decky plugin root must be an existing directory")
        for name in ("plugin.json", "main.py"):
            path = self.root / name
            if not path.is_file() or path.resolve().parent != self.root:
                raise ValueError(f"Decky plugin requires an original {name} in its root")
        try:
            manifest = json.loads((self.root / "plugin.json").read_text(encoding="utf-8"))
            package_path = self.root / "package.json"
            package = (
                json.loads(package_path.read_text(encoding="utf-8"))
                if package_path.is_file()
                else {}
            )
        except (OSError, ValueError) as error:
            raise ValueError("Invalid Decky package metadata") from error
        if not isinstance(manifest, dict) or not isinstance(package, dict):
            raise ValueError("Decky package metadata must be objects")
        decision = self._flag_rules.decide(manifest.get("flags", []), name=manifest.get("name"))
        if not decision["allowed"]:
            raise ValueError(decision["note"])
        api_version = manifest.get("api_version", 0)
        if type(api_version) is not int or api_version < 0:
            raise ValueError("Decky api_version must be a non-negative integer")
        name = manifest.get("name")
        version = package.get("version", "unknown")
        if not isinstance(name, str) or not name.strip() or not isinstance(version, str):
            raise ValueError("Decky plugin name and version must be strings")
        for directory in (self.config, self.data, self.logs):
            if directory == self.root or self.root in directory.parents:
                raise ValueError(
                    "Framey state directories must be outside the original plugin root"
                )
        return {
            "name": name,
            "version": version,
            "author": manifest["author"] if isinstance(manifest.get("author"), str) else "",
            "api_version": api_version,
            "compatibility": "framey",
        }

    @staticmethod
    def _migrate_paths(*paths):
        for path in paths:
            if not isinstance(path, str):
                raise TypeError("Legacy migration paths must be path strings")
            if not path or "\0" in path:
                raise ValueError("Legacy migration paths must be non-empty valid paths")

    @classmethod
    def _migrate(cls, *sources):
        # Deliberately never touch arbitrary external settings or pretend to move them.
        cls._migrate_paths(*sources)
        existing = False
        for source in sources:
            try:
                os.lstat(source)
            except FileNotFoundError:
                continue
            existing = True
        if existing:
            raise NotImplementedError(
                "Migration of existing legacy Decky state is unsupported by Framey"
            )
        return {source: "" for source in sources}

    @classmethod
    def _migrate_any(cls, target, *sources):
        # Nothing is ever moved, so the target is only checked, under the same rule.
        cls._migrate_paths(target)
        return cls._migrate(*sources)

    async def _emit(self, event, *args):
        if self.emit is None:
            raise NotImplementedError("No Framey event transport is configured")
        payload = list(args)
        if (
            isinstance(event, str)
            and event
            and (event == _COMPAT_EVENT_WIRE or not _PLAIN_EVENT.fullmatch(event))
        ):
            payload = {"v": 1, "name": event, "args": payload}
            event = _COMPAT_EVENT_WIRE
        try:
            result = self.emit(event, payload)
            return await result if inspect.isawaitable(result) else result
        except Exception as error:
            # The plugin's own work, such as its _main, has nobody to tell and must go on. The log names it.
            if _answering.get() or getattr(error, "code", None) != "too_large":
                raise
            return False

    def _install_context(self, metadata):
        self._saved_path = list(sys.path)
        self._saved_env = dict(os.environ)
        self._saved_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        search = [self.root, self.root / "py_modules"]
        for directory in search:
            if directory.is_dir():
                for path in directory.iterdir():
                    if path.suffix == ".py":
                        self._local_names.add(path.stem)
                    elif path.is_dir():
                        self._local_names.add(path.name)
        bundled_settings = "settings" in self._local_names
        bundled_helpers = "helpers" in self._local_names
        self._local_names.update(
            ("decky", "decky_plugin", "settings", "helpers", "_framey_original_decky_backend")
        )
        self._local_names.update(_LentParts.names())
        for name in list(sys.modules):
            if name.split(".", 1)[0] in self._local_names:
                self._saved_modules[name] = sys.modules.pop(name)
        sys.path[:0] = [str(path) for path in search if path.is_dir()]
        if not bundled_settings:
            sys.modules["settings"] = _settings_module(
                self.config, (self.config, self.data, self.logs), self._home
            )
        if not bundled_helpers:
            sys.modules["helpers"] = _helpers_module(self._person)
        # Last of all, so a part the plugin brings, wherever it keeps it, is always taken first.
        sys.meta_path.append(_LentParts)
        module = types.ModuleType(
            "decky_plugin", "Framey compatibility API; Decky Loader is not installed"
        )
        module.__version__ = "1.0.0"  # Of this module, as plugins know it from Decky.
        # Where `logger` writes. Plugins read it, and have programs write to it.
        log = self.logs / "plugin.log"
        log.touch(mode=0o600)
        constants = {
            "DECKY_PLUGIN_DIR": str(self.root),
            "DECKY_PLUGIN_SETTINGS_DIR": str(self.config),
            "DECKY_PLUGIN_RUNTIME_DIR": str(self.data),
            "DECKY_PLUGIN_LOG_DIR": str(self.logs),
            "DECKY_PLUGIN_LOG": str(log),
            "DECKY_PLUGIN_NAME": metadata["name"],
            "DECKY_PLUGIN_VERSION": metadata["version"],
            "DECKY_PLUGIN_AUTHOR": metadata["author"],
            "DECKY_HOME": str(self.decky_home),
            "DECKY_USER_HOME": str(self._home),
            "DECKY_USER": self._person.name_or_nothing(),
            # These two are the administrator's own while it runs as one.
            "HOME": str(Path.home()),
            "USER": "root" if self._person.account else self._person.name_or_nothing(),
            "DECKY_VERSION": "Framey compatibility (Decky Loader is not installed)",
        }
        for name, value in constants.items():
            setattr(module, name, value)
            os.environ[name] = value
        if self.logger is None:
            self.logger = logging.getLogger("framey.decky." + metadata["name"])
        module.logger = self.logger
        self._prepare_programs(module.logger)
        module.emit = self._emit
        module.migrate_settings = self._migrate
        module.migrate_runtime = self._migrate
        module.migrate_logs = self._migrate
        module.migrate_any = self._migrate_any
        sys.modules["decky"] = sys.modules["decky_plugin"] = module
        importlib.invalidate_caches()

    def _restore_context(self):
        global _active_backend
        if self._saved_path is None:
            return
        for name, module in list(sys.modules.items()):
            filename = getattr(module, "__file__", None)
            local = False
            if isinstance(filename, str):
                try:
                    local = self.root in Path(filename).resolve().parents
                except (OSError, ValueError):
                    pass
            if name.split(".", 1)[0] in self._local_names or local:
                sys.modules.pop(name, None)
        sys.modules.update(self._saved_modules)
        sys.path[:] = self._saved_path
        if _LentParts in sys.meta_path:
            sys.meta_path.remove(_LentParts)
        sys.dont_write_bytecode = self._saved_bytecode
        if self._saved_output is not None:
            os.dup2(self._saved_output, 1)
            os.close(self._saved_output)
            self._saved_output = None
        if self._saved_starts is not None:
            self._saved_starts()
            self._saved_starts = None
        os.environ.clear()
        os.environ.update(self._saved_env)
        self._saved_path = None
        self._saved_env = None
        self._saved_modules.clear()
        importlib.invalidate_caches()
        if _active_backend is self:
            _active_backend = None

    async def _invoke(self, method, *args, **kwargs):
        function = getattr(self._plugin, method)
        if not callable(function):
            raise TypeError("Decky RPC target is not callable")
        if self._api_version == 0:
            result = function(self._plugin, *args, **kwargs)
        else:
            result = function(*args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    async def _run_main(self):
        """The plugin's _main, beside its calls: when it fails, the log says so and the calls go on.

        Two failures are not for the log alone. Framey makes room when it hears that memory ran out,
        and a failure that a stop has caused belongs to that stop.
        """
        try:
            await self._invoke("_main")
        except asyncio.CancelledError:
            if self._main_ending:
                raise
            self.logger.info("The plugin's background part (_main) was cancelled.")
        except Exception as error:
            if self._main_ending or _ran_out(error):
                raise
            # A long trace is cut off at its end, so the error itself comes first.
            self.logger.error(
                "The plugin's background part (_main) stopped: %s: %s. Its other functions go on.",
                type(error).__name__,
                error,
                exc_info=True,
            )

    async def _start_main(self):
        self._main_again = False
        self._main_task = asyncio.create_task(self._run_main())
        # Let immediate initialization complete without awaiting a long-running loop.
        await asyncio.sleep(0)
        self._check_main()

    def _check_main(self):
        if self._main_task is not None and self._main_task.done():
            if self._main_task.cancelled():
                raise RuntimeError("Decky plugin main task was cancelled")
            try:
                self._main_task.result()
            except BaseException as error:
                if _ran_out(error):
                    # Framey makes room each time it hears this, so say it once for each failure.
                    # Letting go of the task also frees what the failed _main still held.
                    self._main_task, self._main_again = None, True
                raise

    def own_jobs(self):
        """The plugin's unfinished tasks that run its own code, its _main among them."""
        found = set()
        for task in asyncio.all_tasks():
            code = getattr(task.get_coro(), "cr_code", None)
            if task is self._main_task or (
                code is not None and code.co_filename.startswith(str(self.root) + os.sep)
            ):
                found.add(task)
        return found

    async def start(self):
        """Validate, import, migrate and schedule the original backend explicitly."""
        global _active_backend
        if self._state != "new":
            raise RuntimeError("Decky backend has already been started or stopped")
        if _active_backend is not None:
            raise RuntimeError("Only one Decky backend may be active in a worker process")
        metadata = self._metadata()
        self._api_version = metadata["api_version"]
        _active_backend = self
        try:
            own = (self.decky_home / name for name in ("settings", "data", "logs"))
            for directory in (self.config, self.data, self.logs, *own):
                directory.mkdir(parents=True, exist_ok=True)
            self._install_context(metadata)
            spec = importlib.util.spec_from_file_location(
                "_framey_original_decky_backend", self.root / "main.py"
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            source = (self.root / "main.py").read_bytes()
            spec.loader.exec_module(module)
            applied = self._patch_registry.apply_known_patches(module, source, self._home)
            metadata["framey_patches"] = {
                "registry_version": self._patch_registry.REGISTRY_VERSION,
                "applied": applied,
            }
            plugin_class = module.Plugin
            if not isinstance(plugin_class, type):
                raise TypeError("Decky main.py must export a Plugin class")
            self._plugin = plugin_class() if self._api_version > 0 else plugin_class
            if hasattr(self._plugin, "_migration"):
                await self._invoke("_migration")
            self._state = "running"
            if hasattr(self._plugin, "_main"):
                await self._start_main()
            return metadata
        except BaseException:
            try:
                await self.stop()
            except BaseException:
                pass
            # A directory failure can happen before an import context was installed.
            if _active_backend is self:
                _active_backend = None
            self._state = "stopped"
            raise

    async def call(self, method, args, legacy=False, *, result_envelope_version=None):
        """Dispatch public RPC with the package's original argument convention."""
        if result_envelope_version is not None and (
            type(result_envelope_version) is not int or result_envelope_version != 1
        ):
            raise ValueError("Unsupported Framey RPC result envelope version")
        if not isinstance(method, str) or not method.isidentifier() or method.startswith("_"):
            raise ValueError("Decky RPC requires a public method name")
        if type(legacy) is not bool:
            raise TypeError("legacy must be a boolean")
        if not isinstance(args, dict if legacy else list):
            raise TypeError(
                "Legacy RPC requires a keyword object; modern RPC requires an argument list"
            )
        if legacy != (self._api_version == 0):
            raise ValueError("RPC argument protocol does not match this plugin's api_version")
        if self._state != "running":
            raise RuntimeError("Decky backend is not running")
        if self._main_again:
            await self._start_main()
        self._check_main()
        token = _answering.set(True)
        try:
            result = (
                await self._invoke(method, **args) if legacy else await self._invoke(method, *args)
            )
        finally:
            _answering.reset(token)
        if result_envelope_version == 1:
            return {"__framey_decky_rpc_result__": 1, "value": result}
        return result

    async def stop(self, removed=False):
        """Unload, cancel and await main, and restore the worker's original context.

        `removed`: the person removes the plugin, so it may also undo what it did to the system.
        """
        if self._state == "stopped":
            return
        error = None
        for hook in ("_unload", "_uninstall") if removed else ("_unload",):
            if hook in self._ended or not hasattr(self._plugin, hook):
                continue  # A stop that was cut off is followed by another. Nothing runs twice.
            self._ended.add(hook)
            # Before a removal, a slow _unload must leave time for _uninstall.
            limit = UNLOAD_WAIT if removed and hook == "_unload" else None
            clock = asyncio.timeout(limit)
            try:
                async with clock:
                    await self._invoke(hook)
            except asyncio.CancelledError as failure:
                if asyncio.current_task().cancelling():
                    error = error or failure
                    break  # Framey's time is up, so nothing new begins.
                # The plugin ended a task of its own and waited for it.
                error = error or RuntimeError(f"its {hook} was cut off by the plugin itself")
            except BaseException as failure:
                slow = f"its {hook} did not end within {limit} seconds"
                error = error or (TimeoutError(slow) if clock.expired() else failure)
        try:
            task = self._main_task
            if task is not None:
                cancelling = not task.done()
                if cancelling:
                    self._main_ending = True
                    task.cancel()
                try:
                    await task
                except asyncio.CancelledError as failure:
                    if not cancelling and error is None:
                        error = failure
                except BaseException as failure:
                    if error is None:
                        error = failure
        finally:
            self._restore_context()
            self._plugin = None
            self._main_task = None
            self._state = "stopped"
        if error is not None:
            raise error
