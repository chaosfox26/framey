"""What a plugin backend may ask for in its manifest, and the error every refusal uses."""

LIMITS = {
    "timeout": (10, 1, 60),
    "idle": (120, 10, 3600),
    "concurrency": (1, 1, 8),
    "memory_mb": (32, 16, 64),
    "startup_timeout": (10, 1, 60),
}
MEMORY_SUM = 100
META_KEYS = ("id", "name", "version", "api", "data_version")


class BackendError(RuntimeError):
    wait: float | None = None  # seconds until a new try makes sense, where that is known

    def __init__(self, code, message, stage=None, trace=None):
        message = str(message)[:300]
        super().__init__(message)
        self.code, self.message, self.stage, self.trace = code, message, stage, trace


def number(value, key):
    default, low, high = LIMITS[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return min(max(value, low), high)


def limits(meta):
    if meta.get("_framey_1_0") is True:
        import fy_old_plugins  # it has said that this plugin was made for 1.0, so it is there

        return fy_old_plugins.limits()
    b = meta.get("backend") if isinstance(meta.get("backend"), dict) else {}
    decky = meta.get("decky_compat")
    return {
        "timeout": number(b.get("timeout", meta.get("timeout")), "timeout"),
        "idle": number(b.get("idle"), "idle"),
        "keepalive": b.get("keepalive") is True,
        "on_wake": b.get("start_on_wake") is True,
        # It never stops only because nobody uses it. For another plugin it may have to rest: see fy_early.
        "goes_on": b.get("keepalive") is True or b.get("start_with_framey") is True,
        "concurrency": int(number(b.get("concurrency"), "concurrency")),
        "memory_mb": int(number(b.get("memory_mb"), "memory_mb")),
        "startup_timeout": number(b.get("startup_timeout"), "startup_timeout"),
        # Framey fetched programs for it, so it answers for the memory they take.
        "programs_count": isinstance(decky, dict) and decky.get("programs") is True,
    }


def identity(meta):
    out = {}
    for key in META_KEYS:
        value = meta.get(key)
        if isinstance(value, str):
            out[key] = value[:200]
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = value
    if "decky_compat" in meta or meta.get("_framey_decky_managed") is True:
        marker = meta.get("decky_compat")
        out["decky_compat"] = {
            key: marker[key]
            for key in ("profile", "runtime_abi", "wrapper_version")
            if isinstance(marker, dict) and type(marker.get(key)) is int
        }
        if isinstance(marker, dict) and marker.get("administrator"):
            # Such a plugin has a second copy, and the two have to be the same package.
            out["decky_compat"]["sha256"] = marker.get("sha256")
    return out
