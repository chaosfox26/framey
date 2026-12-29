from pathlib import Path

# Linux keeps facts about the headset in files.
POWER = Path("/sys/class/power_supply")


def call(method, arg):
    for file in POWER.glob("*/capacity"):
        kind = (file.parent / "type").read_text()
        if kind.strip() == "Battery":
            full = int(file.read_text())
            return {"percent": full}
    return {"error": "No battery found"}
