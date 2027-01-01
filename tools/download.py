"""Builds the copy of Framey that people download, to see what is in it.

GitHub makes its downloads with `git archive`, which leaves out what
.gitattributes marks export-ignore. Framey's updater and the Framey App both use
such a download, and versions already on headsets refuse one with more than 500
entries. Folders count too.
"""

import io
import os
import subprocess
import tempfile
import zipfile

REFUSED_ABOVE = 500  # by versions that people already have
# Room to spare below that. On 31 December 2026 it was 488, too close for anybody's next piece. With the cards in one
# file and without what nobody reads on a headset it is 409, and the pieces under way bring 5 to 10. Whoever reaches 450
# has about 50 left: look first for what can stay out (.gitattributes), and do not raise this number.
WANTED_AT_MOST = 450


def zip_of(root, name="framey-" + "0" * 40, kind="zip"):
    """The download as it would be if every current file were committed now.

    Framey's updater gets a zip from GitHub, and the Framey App a tar.gz.
    """
    with tempfile.TemporaryDirectory() as folder:
        # Git gets its own list and storage here, so the repository itself is not touched.
        environment = {
            **os.environ,
            "GIT_INDEX_FILE": folder + "/index",
            "GIT_OBJECT_DIRECTORY": folder,
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": git(root, "rev-parse", "--git-path", "objects")
            .decode()
            .strip(),
        }
        git(root, "add", "--all", env=environment)
        tree = git(root, "write-tree", env=environment).decode().strip()
        return git(
            root, "archive", "--format=" + kind, "--prefix=%s/" % name, tree, env=environment
        )


def git(root, *command, env=None):
    run = subprocess.run(["git", *command], cwd=root, env=env, capture_output=True, check=True)
    return run.stdout


def entries(data):
    """Every file and folder in the download, without the folder around them all."""
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    return [name.split("/", 1)[1] for name in names]
