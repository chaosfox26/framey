"""Say in plain words whether a listed plugin fits this Framey and this headset."""

import fy_pkg

LABELS = {
    "compatible": "Requirements match",
    "incompatible": "Not compatible",
    "unverified": "Unverified",
}
MATCHES = (
    "Declared requirements match this Framey version and headset architecture. "
    "VR behavior has not been verified."
)
UNDECLARED = "The plugin does not declare enough requirements to verify support for this headset."


def decide(manifest, host):
    return fy_pkg.decide(manifest, host.VERSION, host.PLATFORM, getattr(host, "API_GENERATION", 1))


def _explain(message, platform):
    if message.startswith("built for "):
        if platform == "linux-aarch64":
            return "Built for a different processor; this headset needs an ARM64 build."
        return "Built for a different processor than this device uses."
    if message.startswith("needs API generation "):
        return "Needs a newer Framey plugin interface than this version provides."
    if message.startswith("needs Framey "):
        return "Needs a newer version of Framey."
    if message.startswith("supports Framey up to "):
        return "Supports an older version of Framey."
    return "The plugin's compatibility requirements could not be verified."


def describe(decision, platform, platform_declared):
    """The compatibility block of a catalog row, built from what the plugin declares."""
    status = "unverified"
    if decision["state"] == "incompatible":
        status = "incompatible"
    elif decision["state"] == "ok" and platform_declared:
        status = "compatible"
    reasons = [_explain(message, platform) for message in decision["reasons"]]
    reason = {"incompatible": " ".join(reasons), "compatible": MATCHES}.get(status, UNDECLARED)
    return {
        "status": status,
        "label": LABELS[status],
        "reason": reason,
        "reasons": reasons or [reason],
        "basis": "declared_requirements",
        "runtime_verified": False,
    }
