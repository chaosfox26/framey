"""Watches folders by looking again and again, only while a plugin has asked for it."""

import logging
import os
import threading

from .events import FileSystemEvent

PAUSE = 1  # Seconds between two looks.
MOST = 20000  # Files and folders. A plugin that watches the whole home must not use up the chip.


class Observer(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self._watched, self._ended = [], threading.Event()

    def schedule(self, event_handler, path, recursive=False):
        self._watched.append((event_handler, os.fspath(path), recursive))

    def stop(self):
        self._ended.set()

    def run(self):
        seen = [_look(path, deep) for _, path, deep in self._watched]
        while not self._ended.wait(PAUSE):
            for number, (handler, path, deep) in enumerate(self._watched):
                before, seen[number] = seen[number], _look(path, deep)
                for event in _changes(before, seen[number]):
                    try:
                        handler.dispatch(event)
                    except Exception:  # A plugin's own fault must not end its watching.
                        logging.getLogger("watchdog").exception("A handler failed")


def _look(path, deep):
    """{path: (is it a folder, when written, how large)}"""
    found, folders = {}, [path]
    while folders and len(found) < MOST:
        try:
            entries = list(os.scandir(folders.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                state, folder = entry.stat(), entry.is_dir()
                if folder and deep and not entry.is_symlink():
                    folders.append(entry.path)
            except OSError:
                continue
            found[entry.path] = (folder, state.st_mtime_ns, state.st_size)
    return found


def _changes(before, after):
    for path in before.keys() - after.keys():
        yield FileSystemEvent(path, "deleted", before[path][0])
    for path, state in after.items():
        if path not in before:
            yield FileSystemEvent(path, "created", state[0])
        elif before[path] != state:
            yield FileSystemEvent(path, "modified", state[0])
