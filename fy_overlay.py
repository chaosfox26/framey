import ctypes as c
import math
import os
import sys
import threading

import fy_platform


LIBRARY = fy_platform.OVERLAY_LIBRARY
VERSION = fy_platform.OVERLAY_INTERFACE
OWN_KEY = fy_platform.PANEL_OVERLAY.encode()
STEAM_KEY = fy_platform.MAIN_OVERLAY.encode()
BAR_KEY = fy_platform.BAR_OVERLAY.encode()
OVERLAY, BACKGROUND = 2, 3  # Kinds of program, from Valve's openvr.h.
STANDING = 1
WINDOW_WIDTH, WINDOW_HEIGHT = 800, 720  # As fy_overlay_browser makes it.
WIDTH_RATIO = WINDOW_WIDTH / 1280
LAUNCHER_MIN_WIDTH = 382
LAUNCHER_MAX_WIDTH = 662
LAUNCHER_HEIGHT = 140
GAP = 0.04
BAR_GAP = 0.01
INTERACTIVE = 65536
SILENT = "SteamVR connection is unavailable"


class Matrix34(c.Structure):
    _fields_ = [("m", (c.c_float * 4) * 3)]


class Vector2(c.Structure):
    _fields_ = [("v", c.c_float * 2)]


_I = c.c_int32
_H = c.c_uint64
_P = c.POINTER
_TYPES = {
    "find": (_I, (c.c_char_p, _P(_H))),
    "key": (c.c_uint32, (_H, _P(c.c_char), c.c_uint32, _P(_I))),
    "flag": (_I, (_H, _I, c.c_bool)),
    "set_width": (_I, (_H, c.c_float)),
    "width": (_I, (_H, _P(c.c_float))),
    "transform": (_I, (_H, _I, _P(Matrix34))),
    "show": (_I, (_H,)),
    "hide": (_I, (_H,)),
    "visible": (c.c_bool, (_H,)),
    "coordinates": (_I, (_H, _I, Vector2, _P(Matrix34))),
    "mouse_scale": (_I, (_H, _P(Vector2))),
    "dashboard": (c.c_bool, ()),
}
_SIGNATURES = {name: (fy_platform.OVERLAY_SLOTS[name], *types) for name, types in _TYPES.items()}
_SESSION = threading.RLock()
_OWNER = None


class _Failure(Exception):
    """`code` says what is not as expected; see WINDOW_PROBLEMS in fy_platform."""

    def __init__(self, text, code="window_refused"):
        super().__init__(text)
        self.code = code


def _frame(pose, width):
    if not math.isfinite(width) or width <= 0:
        raise _Failure("Steam panel size is unavailable", "steam_window_unavailable")
    values = [[float(pose.m[r][k]) for k in range(4)] for r in range(3)]
    if not all(math.isfinite(v) for row in values for v in row):
        raise _Failure("Steam panel pose is invalid", "steam_window_unavailable")
    lengths = [math.sqrt(sum(values[r][k] ** 2 for r in range(3))) for k in range(3)]
    scale = sum(lengths) / 3
    if not math.isfinite(scale) or scale <= 0 or max(lengths) - min(lengths) > scale * 0.001:
        raise _Failure("Steam panel pose is invalid", "steam_window_unavailable")
    rotation = [[values[r][k] / scale for k in range(3)] for r in range(3)]
    for a in range(3):
        for b in range(a, 3):
            dot = sum(rotation[r][a] * rotation[r][b] for r in range(3))
            if abs(dot - (1 if a == b else 0)) > 0.02:
                raise _Failure("Steam panel pose is invalid", "steam_window_unavailable")
    a, b, d = rotation
    det = (
        a[0] * (b[1] * d[2] - b[2] * d[1])
        - a[1] * (b[0] * d[2] - b[2] * d[0])
        + a[2] * (b[0] * d[1] - b[1] * d[0])
    )
    if abs(det - 1) > 0.02:
        raise _Failure("Steam panel pose is invalid", "steam_window_unavailable")
    return values, rotation, width * scale


def _placed_pose(values, rotation, axis, offset, own_width):
    out = Matrix34()
    for r in range(3):
        for k in range(4):
            out.m[r][k] = values[r][3] + offset * rotation[r][axis] if k == 3 else rotation[r][k]
    if (
        not math.isfinite(own_width)
        or own_width <= 0
        or not all(math.isfinite(v) for row in out.m for v in row)
    ):
        raise _Failure("Steam panel pose is invalid")
    return own_width, out


def _right_pose(pose, width):
    values, rotation, world_width = _frame(pose, width)
    own_width = c.c_float(world_width * WIDTH_RATIO).value
    offset = world_width / 2 + own_width / 2 + GAP
    return _placed_pose(values, rotation, 0, offset, own_width)


def _above_pose(pose, width, pixel_width=LAUNCHER_MIN_WIDTH, pixel_height=LAUNCHER_HEIGHT):
    values, rotation, world_width = _frame(pose, width)
    own_width = c.c_float(world_width * pixel_width / 1280).value
    offset = own_width * pixel_height / pixel_width / 2 + BAR_GAP
    return _placed_pose(values, rotation, 1, offset, own_width)


class NativeOverlay:
    def __init__(self, enabled=False):
        self.enabled = enabled is True
        self.available = False
        self.error = (
            "Native panel is disabled" if not self.enabled else "Native panel has not been checked"
        )
        self.problem = None
        self._closed = False
        self._initialized = False
        self._lib = None
        self._api = {}
        self._shutdown = None

    @staticmethod
    def supported():
        return sys.platform == "linux" and c.sizeof(c.c_void_p) == 8 and os.path.isfile(LIBRARY)

    @property
    def last_error(self):
        return self.error

    def _result_of(self, error=None):
        """Record how the last operation ended: a _Failure, plain text, or None for success."""
        self.error = None if error is None else str(error)
        self.problem = None if error is None else getattr(error, "code", "window_refused")

    def _release(self):
        global _OWNER
        self.available = False
        self._api.clear()
        try:
            if self._initialized and self._shutdown is not None:
                self._shutdown()
        except Exception:
            pass
        finally:
            self._initialized = False
            self._shutdown = None
            self._lib = None
            if _OWNER is self:
                _OWNER = None

    def probe(self):
        global _OWNER
        with _SESSION:
            if self._closed:
                self.error = "Native panel is closed"
            elif not self.enabled:
                self._release()
                self.error = "Native panel is disabled"
            elif self.available:
                return {"available": True, "error": None}
            else:
                try:
                    if (
                        sys.platform != "linux"
                        or c.sizeof(c.c_void_p) != 8
                        or c.sizeof(Matrix34) != 48
                        or c.sizeof(Vector2) != 8
                    ):
                        raise _Failure("Native panel ABI is unavailable", "interface_unavailable")
                    if _OWNER is not None and _OWNER is not self:
                        raise _Failure("Native panel connection is already in use", "popup_closing")
                    try:
                        lib = c.CDLL(LIBRARY, mode=os.RTLD_LOCAL | os.RTLD_NOW)
                    except OSError:
                        raise _Failure(
                            "Native panel connection is unavailable", "library_unavailable"
                        ) from None
                    exports = (
                        ("VR_InitInternal2", c.c_uint32, [_P(_I), _I, c.c_char_p]),
                        ("VR_ShutdownInternal", None, []),
                        ("VR_IsInterfaceVersionValid", c.c_bool, [c.c_char_p]),
                        ("VR_GetGenericInterface", c.c_void_p, [c.c_char_p, _P(_I)]),
                    )
                    for name, restype, argtypes in exports:
                        fn = getattr(lib, name)
                        fn.restype, fn.argtypes = restype, argtypes
                    err, token = _I(0), 0
                    # An overlay's connection may start SteamVR. A background program's never
                    # does, so ask as one first whether SteamVR is running.
                    lib.VR_InitInternal2(c.byref(err), BACKGROUND, None)
                    if not err.value:
                        lib.VR_ShutdownInternal()
                        token = lib.VR_InitInternal2(c.byref(err), OVERLAY, None)
                    if err.value:
                        raise _Failure(SILENT, "steamvr_unavailable")
                    self._initialized = True
                    self._lib, self._shutdown, _OWNER = lib, lib.VR_ShutdownInternal, self
                    if not token:
                        raise _Failure(SILENT, "steamvr_unavailable")
                    if not lib.VR_IsInterfaceVersionValid(VERSION):
                        raise _Failure("Native panel ABI is unavailable", "interface_unavailable")
                    table = lib.VR_GetGenericInterface(b"FnTable:" + VERSION, c.byref(err))
                    if err.value or not table:
                        raise _Failure("Native panel ABI is unavailable", "interface_unavailable")
                    slots = c.cast(table, _P(c.c_void_p))
                    for name, (index, restype, argtypes) in _SIGNATURES.items():
                        if not slots[index]:
                            raise _Failure(
                                "Native panel ABI is unavailable", "interface_unavailable"
                            )
                        self._api[name] = c.CFUNCTYPE(restype, *argtypes)(slots[index])
                    self.available = True
                    self._result_of()
                except _Failure as e:
                    self._release()
                    self._result_of(e)
                except AttributeError:
                    # The library opened, but a function Framey calls is gone.
                    self._release()
                    self._result_of(
                        _Failure("Native panel connection is unavailable", "interface_unavailable")
                    )
                except Exception:
                    self._release()
                    self._result_of("Native panel connection is unavailable")
            return {"available": self.available, "error": self.error}

    def rest(self):
        """Leave SteamVR while the window is hidden. The next call connects again."""
        with _SESSION:
            self._release()
            self._result_of()
            return {"ok": True, "error": None}

    def close(self):
        with _SESSION:
            self._closed = True
            self._release()
            self.error = "Native panel is closed"

    def _ready(self):
        if not self.probe()["available"]:
            raise _Failure(self.error, self.problem or "window_refused")

    def _key_is(self, handle, key):
        buf, err = c.create_string_buffer(128), _I(0)
        n = self._api["key"](handle, buf, len(buf), c.byref(err))
        return not err.value and n == len(key) + 1 and buf.value == key

    def _find(self, key):
        handle = _H(0)
        if (
            self._api["find"](key, c.byref(handle))
            or not handle.value
            or not self._key_is(handle.value, key)
        ):
            if key == OWN_KEY:
                raise _Failure("Framey panel is unavailable", "window_lost")
            raise _Failure("Steam panel is unavailable", "steam_window_unavailable")
        return handle.value

    def _lookup(self, key):
        with _SESSION:
            try:
                self._ready()
                handle = self._find(key)
                self._result_of()
                return handle
            except _Failure as e:
                self._result_of(e)
            except Exception:
                self._result_of("Native panel lookup failed")
            return None

    def find_own(self):
        return self._lookup(OWN_KEY)

    def find_steam(self):
        return self._lookup(STEAM_KEY)

    def _own(self, handle):
        if not self._key_is(handle, OWN_KEY):
            raise _Failure("Framey panel changed before the operation", "window_lost")

    def _result(self, operation):
        with _SESSION:
            try:
                self._ready()
                operation()
                self._result_of()
                return {"ok": True, "error": None}
            except _Failure as e:
                self._result_of(e)
            except Exception:
                self._result_of("Native panel operation failed")
            return {"ok": False, "error": self.error}

    def _counts(self, target):
        """How far a window counts across and up. Steam's count their pixels, others from 0 to 1."""
        scale = Vector2()
        if self._api["mouse_scale"](target, c.byref(scale)):
            return 1.0, 1.0
        across, up = scale.v
        usable = all(math.isfinite(v) and v > 0 for v in (across, up))
        return (across, up) if usable else (1.0, 1.0)

    def _position(self, target_key, anchor, build_pose):
        if (
            not isinstance(target_key, bytes)
            or not 1 <= len(target_key) <= 127
            or target_key == OWN_KEY
            or not all(32 <= byte <= 126 for byte in target_key)
        ):
            return {"ok": False, "error": "Target panel key is invalid"}

        def operation():
            own, target = self._find(OWN_KEY), self._find(target_key)
            if own == target:
                raise _Failure("Framey panel ownership is invalid")
            width, pose = c.c_float(), Matrix34()
            if self._api["width"](target, c.byref(width)):
                raise _Failure("Target panel size is unavailable", "steam_window_unavailable")
            across, up = self._counts(target)
            coordinates = Vector2((c.c_float * 2)(anchor[0] * across, anchor[1] * up))
            if self._api["coordinates"](target, STANDING, coordinates, c.byref(pose)):
                raise _Failure("Target panel pose is unavailable", "steam_window_unavailable")
            own_width, positioned = build_pose(pose, width.value)
            if self._find(target_key) != target:
                raise _Failure("Target panel changed before the operation")
            self._own(own)
            if self._api["set_width"](own, own_width):
                raise _Failure("Framey panel size could not be set")
            self._own(own)
            if self._api["transform"](own, STANDING, c.byref(positioned)):
                raise _Failure("Framey panel position could not be set")

        return self._result(operation)

    def position_right(self, target_key=STEAM_KEY):
        return self._position(target_key, (0.5, 0.5), _right_pose)

    def position_above_bar(self, anchor_x=0.5, launcher_width=LAUNCHER_MIN_WIDTH):
        if (
            isinstance(anchor_x, bool)
            or not isinstance(anchor_x, (int, float))
            or not math.isfinite(anchor_x)
            or not 0 <= anchor_x <= 1
        ):
            return {"ok": False, "error": "Bar anchor is invalid"}
        if (
            type(launcher_width) is not int
            or not LAUNCHER_MIN_WIDTH <= launcher_width <= LAUNCHER_MAX_WIDTH
        ):
            return {"ok": False, "error": "Launcher size is invalid"}
        return self._position(
            BAR_KEY,
            (anchor_x, 1.0),
            lambda pose, width: _above_pose(pose, width, launcher_width),
        )

    def window_above_bar(self):
        """For a page when SteamVR has no window of Steam to stand beside."""
        return self._position(
            BAR_KEY,
            (0.5, 1.0),
            lambda pose, width: _above_pose(pose, width, WINDOW_WIDTH, WINDOW_HEIGHT),
        )

    def _action(self, name, *args):
        def operation():
            own = self._find(OWN_KEY)
            self._own(own)
            if self._api[name](own, *args):
                raise _Failure("Framey panel operation was refused")

        return self._result(operation)

    def show_own(self):
        return self._action("show")

    def hide_own(self):
        return self._action("hide")

    def interactive(self, enabled):
        if type(enabled) is not bool:
            return {"ok": False, "error": "Native panel interaction setting is invalid"}
        return self._action("flag", INTERACTIVE, enabled)

    def _visible(self, own):
        with _SESSION:
            try:
                self._ready()
                visible = bool(
                    self._api["visible"](self._find(OWN_KEY)) if own else self._api["dashboard"]()
                )
                self._result_of()
                return visible
            except _Failure as e:
                self._result_of(e)
            except Exception:
                self._result_of("Native panel visibility is unavailable")
            return False

    def dashboard_visible(self):
        return self._visible(False)

    def own_visible(self):
        return self._visible(True)

    def steam_visible(self):
        with _SESSION:
            try:
                self._ready()
                visible = bool(self._api["visible"](self._find(STEAM_KEY)))
                self._result_of()
                return visible
            except _Failure as error:
                self._result_of(error)
            except Exception:
                self._result_of("Target panel visibility is unavailable")
            return False
