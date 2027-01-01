"""The names of Decky's `helpers` that only few plugins take: accounts, folders, versions, a download, system services.

Front door: names() gives them all. The three that every other plugin with `helpers` takes are in decky_backend.py.
What belongs to Decky's own server is not here: its token, its middleware and its script would lead nowhere.
"""

import asyncio
import grp
import hashlib
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# A program of the system that hangs must not hold the plugin for ever.
PATHS_WITHIN, SERVICE_WITHIN = 10, 90
SILENT = 60  # Seconds without a byte, and the download has failed.
LOOK = 8 << 20  # So often a download looks at the free space.
RESERVE = 1_000_000_000  # What it leaves free, as Framey's own (fy_download.py). On a small drive a tenth.
PYTHON = "/usr/bin/python3"
loading = []  # The places of files that load now.


def names(person, decky_home, version, log, download, data):
    """person: whose headset it is. download: Framey's own for this plugin, or None. data: the folder that it loads to.

    A plugin with the administrator's rights has its data elsewhere. Framey's download would never arrive there, so it
    fetches by itself, as Decky does. That gives it nothing new: its Python may reach any address anyway."""
    services = Services(bool(person.account), log)

    def group_id():
        return person.entry().pw_gid

    def user_group(file_path=None):
        return grp.getgrgid(group_id() if file_path is None else os.stat(file_path).st_gid).gr_name

    def home_path(username=None):
        return pwd.getpwuid(os.geteuid()).pw_dir if username == "root" else str(person.home())

    def make_folder(path):
        path = os.path.realpath(path)
        os.makedirs(path, exist_ok=True)
        if person.account:  # Without the administrator's rights it is the person's already.
            for folder, _, files in os.walk(path):
                for one in (folder, *(os.path.join(folder, file) for file in files)):
                    os.chown(one, person.user_id(), group_id(), follow_symlinks=False)

    def python_paths():
        try:
            found = subprocess.run(
                [
                    PYTHON if os.path.exists(PYTHON) else sys.executable,
                    "-c",
                    "import sys; print('\\n'.join(sys.path))",
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=PATHS_WITHIN,
                env={},
                user=person.user_id() if person.account else None,
            )
        except (OSError, subprocess.SubprocessError) as problem:
            log.warning("get_system_pythonpaths did not work: %s", type(problem).__name__)
            return []
        return [line.strip() for line in found.stdout.splitlines() if line.strip()]

    async def bring(url, binHash, path):
        """Whether the file is at `path` now, and is exactly the one with this SHA-256."""
        try:
            if download is None and not person.account:
                raise ValueError("This needs a newer Framey")
            if not os.access(os.path.dirname(path), os.W_OK):
                raise ValueError("The folder is not there, or the plugin may not write in it")
            if person.account:
                await asyncio.to_thread(fetch, url, binHash, path)
                return True
            name = "helpers-" + hashlib.sha256(("%s\n%s" % (url, path)).encode()).hexdigest()[:16]
            await download(url, name, sha256=binHash)
            await asyncio.to_thread(put, Path(data) / name, path)
            return True
        except Exception as problem:  # As Decky: the plugin hears False, and the log says why.
            if hasattr(problem, "close"):  # A server's refusal is an open answer as well.
                problem.close()
            log.error("download_remote_binary_to_path did not work: %s", problem)
            return False

    return {
        "SSHD_UNIT": "sshd.service",
        "REMOTE_DEBUGGER_UNIT": "steam-web-debug-portforward.service",
        "user_agent": "Framey",
        "get_homebrew_path": lambda home_path=None: str(decky_home),
        "get_home_path": home_path,
        "get_loader_version": lambda: version,
        "get_system_pythonpaths": python_paths,
        "mkdir_as_user": make_folder,
        "download_remote_binary_to_path": bring,
        "set_user": lambda: None,
        "set_user_group": user_group,
        "get_user_group": user_group,
        "get_user_group_id": group_id,
        "get_user_owner": lambda file_path: pwd.getpwuid(os.stat(file_path).st_uid).pw_name,
        "get_effective_user_id": os.geteuid,
        "get_effective_user": lambda: pwd.getpwuid(os.geteuid()).pw_name,
        "get_effective_user_group_id": os.getegid,
        "get_effective_user_group": lambda: grp.getgrgid(os.getegid()).gr_name,
        "is_systemd_unit_active": services.active,
        "start_systemd_unit": services.start,
        "stop_systemd_unit": services.stop,
    }


def fetch(url, sha256, path):
    """The file to its place, if it is exactly the one with this SHA-256. An older one stays until then."""
    import urllib.request

    if not str(url).lower().startswith(("https://", "http://")):
        raise ValueError("That is not a web address")
    asked, seen = urllib.request.Request(url, headers={"User-Agent": "Framey"}), hashlib.sha256()
    folder, name = os.path.split(path)
    begins = ".fy-%s-" % hashlib.sha256(os.fsencode(name)).hexdigest()[:16]
    alone, part = path not in loading, ""
    loading.append(path)
    try:
        if alone:  # When the plugin ends, its helper ends at once and leaves what it had.
            for old in Path(folder).glob(begins + "*.part"):
                old.unlink(missing_ok=True)
        descriptor, part = tempfile.mkstemp(prefix=begins, suffix=".part", dir=folder)
        with (
            open(descriptor, "wb") as file,
            urllib.request.urlopen(asked, timeout=SILENT) as answer,
        ):
            has_room(folder, answer.length or 0)
            since = 0
            while piece := answer.read(1 << 16):
                file.write(piece)
                seen.update(piece)
                since += len(piece)
                if since >= LOOK:
                    since = 0
                    has_room(folder)
        # A connection that broke off shows here as well.
        if seen.hexdigest() != str(sha256).lower():
            raise ValueError("The file is not the one that was named, or it is not whole")
        os.chmod(part, 0o644)
        os.replace(part, path)
    finally:
        loading.remove(path)
        if part:
            Path(part).unlink(missing_ok=True)


def has_room(folder, more=0):
    """An administrator could fill the drive to the last byte, and then SteamOS itself has none."""
    drive = os.statvfs(folder)
    keep = min(RESERVE, drive.f_blocks * drive.f_frsize // 10)
    if drive.f_bavail * drive.f_frsize - more < keep:
        raise ValueError("There is not enough free space on the headset for this download")


def put(file, path):
    """To its place, whole or not at all, also when that is on another drive."""
    os.chmod(file, 0o644)
    try:
        os.replace(file, path)
    except OSError:
        part = "%s.part" % path
        shutil.copyfile(file, part)
        os.replace(part, path)
        os.unlink(file)


class Services:
    """Decky's three functions for the system's services. Without the administrator's rights each is False."""

    def __init__(self, allowed, log):
        self.allowed, self.log = allowed, log

    async def _ask(self, what, unit):
        if not self.allowed:
            self.log.warning(
                'System services need the switch "Administrator rights" on this plugin\'s card. '
                "Not done: %s %s",
                what,
                unit,
            )
            return False
        try:
            asked = await asyncio.create_subprocess_exec(
                "systemctl",
                what,
                "--",
                unit,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as problem:
            self.log.error("systemctl could not be started: %s", problem.strerror)
            return False
        try:
            return await asyncio.wait_for(asked.wait(), SERVICE_WITHIN) == 0
        except BaseException as problem:
            if asked.returncode is None:
                asked.kill()
            if not isinstance(problem, TimeoutError):
                raise
            self.log.error("systemctl %s %s did not end in time", what, unit)
            return False

    async def active(self, unit_name):
        return await self._ask("is-active", unit_name)

    async def start(self, unit_name):
        return await self.active(unit_name) or (
            self.allowed and await self._ask("start", unit_name)
        )

    async def stop(self, unit_name):
        if not self.allowed:
            return await self._ask("stop", unit_name)
        return not await self.active(unit_name) or await self._ask("stop", unit_name)
