import framey_api as fy


def call(method, arg):
    if method == "read":
        level = fy.settings.get("level", 50)
        return {"level": level}
    if method == "save" and type(arg) is int:
        fy.settings.set("level", arg)
        return {"ok": True}
    return {"error": "I do not know that"}
