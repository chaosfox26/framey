"""The one function of the Click library that Decky plugins ask for, written for Framey.

Lent to a plugin's helper only when neither the plugin nor the system has Click itself.
"""

import os


def get_app_dir(app_name, roaming=True, force_posix=False):
    """The folder where an app keeps its settings, for Linux. `roaming` matters only on Windows."""
    name = "-".join(app_name.split()).lower()
    if force_posix:
        return os.path.join(os.path.expanduser("~"), "." + name)
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, name)
