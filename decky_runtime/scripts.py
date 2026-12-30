"""Decides which files of a checked Decky package its owner may run.

Decky lets every file of a plugin run. Framey lets two kinds: a file that the package itself marks
as a program, and an unmarked script whose first line names an interpreter of the system. Whoever
can read such a script can already run it through that interpreter, so this gives no new power.
Asked only while a package is checked and copied; a file that arrives later gets nothing.
"""

import re
import stat

START = 256  # The system itself reads no more of a script's first line.
# Never a file of the package, and never a program that starts whatever it is told, such as setsid.
# So: no second word but short options that name nothing else (-mtool would), and after `env` only the interpreter's name.
_NAME = rb"(?:sh|bash|dash|zsh|ksh|python[23]?(?:\.\d+)?|perl|ruby|lua|node)"
_FIRST_LINE = re.compile(
    rb"#![ \t]*(?:/usr)?/bin/(?:env[ \t]+"
    + _NAME
    + rb"|"
    + _NAME
    + rb"(?:[ \t]+-[BEIOSsuex]+)?)[ \t]*(?:\n|\Z)"
)


def is_script(start):
    return start.startswith(b"#!")


def for_an_interpreter(start):
    """Whether its first line names an interpreter of the system, and nothing else."""
    whole = len(start) < START or b"\n" in start  # A line cut off here may name more behind it.
    return whole and _FIRST_LINE.match(start) is not None


def counts(name, info, start):
    """Whether the page before an import counts this file among the scripts that may run.

    A shell also runs a marked file without a first line. Other marked files are mostly parts and
    empty files, which nobody starts.
    """
    return may_run(info, start) and (is_script(start) or name.endswith(".sh"))


def may_run(info, start):
    """info: the file's entry in the archive. start: its first START bytes."""
    if info.create_system == 3 and (info.external_attr >> 16) & stat.S_IXUSR:
        return True
    return for_an_interpreter(start)
