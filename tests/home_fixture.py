"""A home folder of its own for a test whose code looks into the home of whoever runs it."""

import os
import tempfile
from pathlib import Path
from unittest import mock


def own_home(test):
    """An empty home for this one test, which goes with it. Ask for it before Framey is loaded."""
    folder = tempfile.TemporaryDirectory(prefix="fy-home-")
    test.addCleanup(folder.cleanup)
    home = mock.patch.dict(os.environ, HOME=folder.name)
    home.start()
    test.addCleanup(home.stop)
    return Path(folder.name)
