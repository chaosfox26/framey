"""Makes docs/looked-at.md, the page about how each listed plugin was looked at, from the list and what was written down.

`page(plugins, looks)` gives its text. It reads and writes no file, and says nothing that is not in what it was given.
"""

import datetime

NAMES = {
    "files": ("Its files", "They are the files of exactly the commit that the list names, with the same name and version"),
    "package": ("Its package", "Framey's checker for plugin makers accepts it"),
    "asks": ("What it asks for", "Administrator rights, a part inside Steam, devices at home, extra programs, or going on in the background"),
    "internet": ("Internet", "Which addresses stand in its code, and in which file. Whether and when it asks them, only somebody who reads the code can say"),
    "programs": ("Programs", "Compiled programs and their processor, scripts that come with it, and code that starts others"),
    "opened": ("Opening and closing", "Framey opened it in a closed room with a made-up page, closed it, opened it again and turned it off. Nobody saw it, and there was no headset"),
    "old": ("Old calls", "Whether it was made for Framey 1.0, or needs parts that Python no longer has"),
    "large": ("Files over 1 MB", "They take room, and are hard to read"),
}  # fmt: skip
FINE = {"files": "the same", "package": "accepted", "opened": "worked"}
ASKS = {
    "administrator": "administrator rights",
    "privileged": "a protected part outside its folder",
    "steam": "a part that runs inside Steam",
    "home": "devices at home",
    "companions": "programs that it downloads from its project",
    "keepalive": "going on in the background",
}
WHYS = {
    "room": "there was no closed test room",
    "browser": "there was no browser for tests",
    "code": "its code was not at hand",
    "proof": "there was no copy of its project to compare with",
}
TOP = """# How the listed plugins were looked at

<!-- Made by tools/look_at.py from catalog/looked-at.json. Do not change it by hand: run that tool. -->

What was checked in each plugin on Framey's list, on which day, and how it ended. **None of this says that a plugin is
safe.** A plugin can do anything you can do on your headset, so read who made it and what it asks for.

- A check that **did not run** says so. It never counts as fine.
- **To know** is no mistake. It is something you may want to know before you install it.
- Each result is about one exact commit. A newer version starts with nothing.
- What only a person can say, who read the code and when, stands apart from the checks.

| Check | What it looks at |
|---|---|
%s

Want to run them on your own plugin? See [Reading a plugin](review-a-plugin.md#the-checks-that-run-by-themselves).
"""


def day(value):
    at = datetime.date.fromisoformat(value)
    return "%d %s" % (at.day, at.strftime("%B %Y"))


def _count(number, one, more):
    return "%d %s" % (number, one if number == 1 else more) if number else ""


def ending(checks):
    """How all of it ended, in a few words. What went wrong comes first."""
    ends = [check["end"] for check in checks.values()]
    parts = (
        _count(ends.count("fault"), "check went wrong", "checks went wrong"),
        _count(ends.count("not_run"), "check did not run", "checks did not run"),
        _count(ends.count("note"), "thing to know", "things to know"),
    )
    return ", ".join(filter(None, parts)) or "nothing stood out"


def _cell(name):
    """Words out of somebody's package, so that they can neither end the table nor become a link."""
    return "`%s`" % name.replace("`", "'").replace("|", "/")


def _row(key, checks):
    check = checks[key]
    found = ", ".join(
        ASKS.get(name, _cell(name)) if key == "asks" else _cell(name) for name in check["names"]
    )
    end = {
        "fine": FINE.get(key, "nothing stood out"),
        "note": "to know",
        "fault": "**went wrong**",
        "not_run": "**did not run**",
    }[check["end"]]
    if check["end"] == "not_run" and check["why"] in WHYS:
        found = WHYS[check["why"]]
    if key == "opened" and "administrator" in checks["asks"]["names"]:
        found = "; ".join(
            filter(None, [found, "its part with administrator rights was not started"])
        )
    return "| %s | %s | %s |" % (NAMES[key][0], end, found)


def readers(read):
    lines = []
    for one in read:
        if one["by"] == "ai":
            who = "An AI (%s)" % one["name"] if one["name"] else "An AI"
            lines.append(
                "%s read the code on %s. That is not a person's judgement." % (who, day(one["day"]))
            )
        else:
            lines.append("%s read the code on %s." % (one["name"] or "A person", day(one["day"])))
        if one["not_read"]:
            lines.append("Not read: %s." % ", ".join(map(_cell, one["not_read"])))
    if not any(one["by"] == "person" for one in read):
        lines.append("No person has written down yet that they read this version.")
    return lines


def _part(plugin, look):
    source = plugin["source"]
    if plugin["kind"] != "plugin":
        return [
            "## " + plugin["name"],
            "Not looked at here: the list has no package of it. It is set up with the Framey App, from "
            "[its own project](%s)." % source["repository"],
        ]
    head = "## %s %s" % (plugin["name"], plugin["version"])
    if not look:
        return [head, "**Not looked at yet.** Nothing is written down about this version."]
    link = "%s/tree/%s/%s" % (source["repository"], source["commit"], source.get("path", ""))
    return [
        head,
        "**Checked on %s: %s.** The files are [commit %s](%s)."
        % (day(look["day"]), ending(look["checks"]), source["commit"][:10], link.rstrip("/")),
        "\n".join(
            [
                "| Check | How it ended | What was found |",
                "|---|---|---|",
                *(_row(key, look["checks"]) for key in NAMES),
            ]
        ),
        " ".join(readers(look["read"])),
    ]


def page(plugins, looks):
    """plugins: the entries of the list. looks: what fy_catalog_notes.read_looks gave."""
    found = {(x["id"], x["source"], x["commit"], x["path"]): x for x in looks}
    parts = [TOP % "\n".join("| **%s** | %s |" % words for words in NAMES.values())]
    for plugin in plugins:
        source = plugin["source"]
        parts += _part(
            plugin,
            found.get(
                (plugin["id"], source["repository"], source.get("commit"), source.get("path", ""))
            ),
        )
    return "\n\n".join(part.strip() for part in parts) + "\n"
