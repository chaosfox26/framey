import framey_api as fy


async def call(method, arg):
    # Files of your own belong in this folder.
    for name in ("apple", "pear", "plum"):
        file = fy.dirs.data / (name + ".txt")
        file.write_text("A " + name)
    found = await fy.list_dir("data")
    names = [e["name"] for e in found["entries"]]
    return {"names": names}
