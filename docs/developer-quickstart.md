# Make your first plugin

These pages are for the version in development, on the branch `experimental`; the Framey App installs the released one, where the Store and some buttons below are missing. To follow along, [install this version by hand](using.md#install-by-hand).

In a few minutes you will have your own plugin running in the headset. You need a computer with Git and Python 3, and a headset with Framey installed. You do not need Node.js or a build step.

## 1. Copy the example

On your computer:

```sh
git clone --branch experimental https://github.com/chaosfox26/framey.git
cd framey
cp -r examples/hello-plugin lamp
```

`lamp` is your plugin's id. Pick your own: up to 32 lowercase letters, digits, `-` or `_`.

## 2. Name it

Open `lamp/plugin.json` and change these three lines. The `id` must match the folder name.

```json
  "id": "lamp",
  "name": "Lamp",
  "short": "Lamp",
```

Check it. This only reads the files, it does not run them:

```sh
python3 tools/framey_plugin.py validate lamp
```

A good plugin prints its details with `"warnings": []`. Otherwise the message says what to fix.

## 3. Put it on the headset

`frame` is the headset's usual address on your network. Use its IP address if that does not work. The password is the one you set in the headset's Developer settings.

```sh
scp -r lamp steamos@frame:framey/plugins/
```

In the headset, press the Framey icon. **Lamp** is now in **Plugins** (close and open the window if it was already showing). It says "Needs starting":

1. Pick **Lamp**, then press **Start**.
2. Press **Open** and move the slider.

## 4. Change something

In `lamp/backend.py`, change `"Hello, "` to `"Good evening, "`. Then:

1. Run the same `scp` command again.
2. In the headset, open **Plugins > Lamp > More**, then press **Restart**.

That is the whole loop: edit, copy, **Restart**. The slider keeps its value, because settings are stored outside the plugin's folder.

Already working on the headset itself? Link your folder once and skip the copying: `ln -s "$PWD/lamp" ~/framey/plugins/lamp`.

## If it does not work

| You see | Do this |
|---|---|
| The plugin is not in the list | Check the folder name: lowercase, and not a [reserved name](plugins.md#the-folder). Then check `plugin.json` with `validate`. |
| It says it stopped | Open it. The message names the problem, for example `invalid syntax (backend.py, line 1)`. Fix, copy, **Restart**. |
| There is no **Open** button | Press **Start**. A plugin copied in by hand waits for that. |
| It stopped with an error in `backend.py` | The message is short. The full error is in `~/.local/state/framey/lamp/worker.err` on the headset. |
| Nothing changed | Did you copy **and** press **Restart**? |
| Framey itself will not open | Create the empty file `~/.config/framey/safe` on the headset and restart Framey. It starts without plugins. Delete the file when you are done. |

Your plugin's own log is on the headset at `~/.local/state/framey/lamp/plugin.log`. Framey's is:

```sh
journalctl --user -u framey.service -n 100 --no-pager
```

**Reload by itself.** Create the empty file `~/.config/framey/developer` on the headset, then open **Settings > Advanced > More settings > Developer tools** and turn on hot reload for your plugin. If it asks for a restart of Framey first, do that. Hot reload switches off after an hour without changes.

## What the example shows

| File | Its part |
|---|---|
| `plugin.json` | Name, version, and what it needs. |
| `main.js` | The page. `Framey.register` once, then draw in `render(box, api)`. |
| `backend.py` | Python that runs in its own process. `call(method, arg)` answers the page. |

Four habits save the most trouble:

- `render` runs every time the page opens. Do one-time set-up outside it.
- Check the reply: `api.call` never fails loudly, it gives back `{error: "..."}`.
- Check every argument in Python, even ones your own page sends.
- Create timers and listeners through `api` (`api.timeout`, `api.on`). Framey then clears them for you.

When you want more, [Starter](../examples/starter) adds events, notifications, translations, extra pages and the file picker. The [reference](plugins.md) explains every call.

## Share it

```sh
python3 tools/framey_plugin.py pack lamp --output lamp-1.0.0.zip
```

This makes a clean ZIP, leaving out hidden files and anything it does not recognise. Read the `omitted` list it prints.

To let people install it and get updates:

1. Put the plugin in its own public GitHub repository, with `plugin.json` at the top.
2. Add `"source": "https://github.com/YOU/YOUR-PLUGIN"` to `plugin.json`.
3. Raise `version` for each release, and attach the ZIP to a GitHub release.

People can install it with the Framey App's **Add plugin**, or from an `https` link under **Settings > Advanced > Plugin tools**.

Before you say it works on the Steam Frame, try it there. The headset uses an ARM64 processor, so any program you ship needs an ARM64 build. Controls should be at least 48 pixels high.
