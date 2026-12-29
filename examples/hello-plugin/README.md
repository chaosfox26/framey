# Hello

The smallest useful plugin: a slider that remembers its value, a greeting, and a slow call that shows what a time-out looks like. No build step, nothing to install.

Follow the [quickstart](../../docs/developer-quickstart.md) to copy it, rename it and run it.

- **Settings** are saved with `framey_api.settings`, outside this folder, so updates keep them.
- **Every argument is checked** in `backend.py`, even though the page only sends good ones.
- **Late replies are ignored** if you have already left the page. See `current()` in `main.js`.
- **The slow call** waits longer than the 15 seconds `plugin.json` allows, so you can see the error.

It needs Framey 1.0.2 or newer. It contains no programs of its own, so the processor type does not matter. That is not a promise that a changed copy works on every headset: try yours.
