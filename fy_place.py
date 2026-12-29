"""Where in a plugin's own files something went wrong: the file's name and the line."""

import re

PAGE = re.compile(r"\bmain\.js:(\d{1,7})")
UNREADABLE = re.compile(
    r"\(([A-Za-z0-9_.-]+\.py), line (\d{1,7})\)"
)  # as Python ends a SyntaxError
PROGRAM = re.compile(r'File "[^"\n]*/([A-Za-z0-9_.-]+\.py)", line (\d{1,7})')


def of_page(details):
    """From what Chromium says about a script that failed. Its own count starts at 0."""
    details = details if isinstance(details, dict) else {}
    told = str((details.get("exception") or {}).get("description") or "")
    found = PAGE.search(told)
    if found:
        return {"file": "main.js", "line": int(found[1])}
    line = details.get("lineNumber")
    if details.get("url") == "main.js" and type(line) is int:
        return {"file": "main.js", "line": line + 1}
    return None


def of_program(message, trace, folder):
    """From a Python error: the last place in it that belongs to one of the plugin's files."""
    found = PROGRAM.findall(str(trace or "")) + UNREADABLE.findall(str(message))
    for name, line in reversed(found):
        if (folder / name).is_file():
            return {"file": name, "line": int(line)}
    return None
