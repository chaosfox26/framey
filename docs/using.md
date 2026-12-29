# Using Framey

New here? The [README](../README.md) covers installing Framey and adding your first plugin. This page is for everything after that.

[The window](#the-window) · [Plugins](#plugins) · [Store](#store) · [Updates](#updates) · [Settings](#settings) · [When something goes wrong](#when-something-goes-wrong) · [Files Framey keeps](#files-framey-keeps) · [Install by hand](#install-by-hand) · [Remove Framey](#remove-framey) · [Privacy and safety](#privacy-and-safety) · [Not checked yet](#not-checked-yet)

These pages describe the source they come with. The number under **Settings > Updates** is your version. If your window looks different, you have a different one.

## The window

Press the Framey icon on Steam's bottom bar to open or close it. The bar is there whenever Steam's menu is open, including during a game. A small dot on the icon means an update was found.

There are three tabs: **Plugins**, **Store** and **Settings**. Nothing scrolls; longer lists have arrows. With a keyboard or controller, the arrow keys move between buttons and Escape goes back.

If a plugin has its own page, **Open** shows it. The arrow at the top brings you back.

## Plugins

Each plugin has a switch to turn it on or off. Pick a plugin to see its card, which says what Framey knows about it on this headset:

| Card | Meaning |
|---|---|
| Running on this headset | It is on and has reported no problems. |
| Should work on this headset | What it asks for matches this headset. Nobody is claiming to have tried it. |
| Not working right now | It needs something that is off now, such as Decky plugins. |
| Needs a newer Framey, Made for an older Framey | Only Framey's version is in the way. |
| Won't work on this headset | It needs something this headset does not have. The card says what. |
| Not checked on Frame | Its maker did not say what it needs. |

**More** (the dots) has the rest:

| Button | What it does |
|---|---|
| Update | Gets the newest version. |
| Restart | Stops and starts just this plugin. Try it first when something is odd. |
| More tools | Versions, order, hiding, freezing and repair. |
| Go back a version | Undoes the last update. It takes the place of **More tools** while the older version is still kept. |
| Remove | Takes it off. Its settings are kept unless you also choose **Delete its settings too**. |

The same tools are always under **Settings > Advanced > Plugin tools**. Some words there:

- **Hide** removes a plugin's shortcut. It keeps running.
- **Freeze** keeps a plugin on its version. Update all and automatic checks skip it until you choose **Unfreeze**.
- **Repair** installs the same version again and keeps your settings.
- **Versions** lists other releases. Going back asks first, because settings changed by a newer version are not changed back.
- The **https:// link** field installs a plugin from a link to its `.zip`.

You can also add a plugin with the Framey App's **Add plugin**, or by copying its folder to `~/framey/plugins/`. A plugin you copied says "Needs starting": pick it and press **Start**.

## Store

Pick a plugin to read about it, then **Install**. Framey shows who made it and asks once more. Then it says how far it is, such as "Downloading, 25%".

- **To stop an install,** press **Cancel** while it is shown. Nothing is changed then. Once the new files are going in, it is too late, and the button goes away.
- **Closing Framey or leaving the page does not stop it.**
- **If the headset is full,** Framey says so and changes nothing.
- **If a new version does not start,** you get back the version and settings you had. Other files it changed are not put back.

Good to know:

- The list comes from this project on GitHub and is refreshed when it is more than a day old. **Saved list** means you are seeing an older copy: press **Refresh** before installing.
- If GitHub refuses, or asks Framey to slow down, the Store waits before it asks again: 15 minutes, or as long as GitHub says, up to 7 days. **Refresh** cannot shorten that.
- Being listed is not a safety check. It means the plugin is pinned to one exact copy, so what you install is what was listed.
- Hello and Starter are examples for people making plugins.
- **Fan Control** is part of Framey, but the Store cannot install it. It controls cooling and needs the headset's password once, so the [Framey App](https://github.com/chaosfox26/framey-app) installs it, from a signed release.
- A plugin from the Store is updated from the Store's list, not from its project. **Versions** and **Repair** do not apply to it.
- A plugin is called tested on a Steam Frame only when somebody recorded a test of that exact version. Today there are no such records.
- **Search > More filters** opens the full Store, with categories, sorting and other lists. **All details** opens it too. Pick the plugin there to see its permissions and tags. A list from a custom address can be made by anyone, and Framey does not check what is on it.

For plugins made for Decky Loader, see [Decky plugins](decky.md).

## Updates

**Plugins.** Press **Check for updates** at the bottom of the Plugins tab, then **Update**. Framey unpacks and checks the new version before it touches the old one. If the new one will not start, the old one is put back.

**Framey.** Go to **Settings > Updates**. The new version is tried before it replaces yours, then Framey restarts. If the copy from before your last update is still there, Framey asks before it deletes it. To read what is new, open **Versions and notes** there. To undo an update, choose **Roll back** on that page.

Framey looks for updates only when you ask, until you turn on **Settings > Updates**:

- **Check every day** looks once a day. It never installs anything.
- **Framey updates** and **Plugin updates** show a message when one is ready. They need the daily check.

**SteamOS and Steam.** Framey and your plugins are in your home folder, which a SteamOS update does not replace, so there is nothing to prepare or reinstall. If an update changes a part of Steam that Framey needs, Framey opens inside Steam where it can and says why. [After an update](steamos-updates.md) has the details.

One exception, for your headset's cooling: **Fan Control 1.0.2 or older** can leave the fan without control after a SteamOS update. Until you have a newer one, choose **Stock** in Fan Control before you update SteamOS. Version 1.0.3 is made to fix this. It passed with a pretend update and has not been through a real one.

**Test versions.** Set `"channel": "prerelease"` in `loader.json` and create the `developer` file. Both are described under [Files Framey keeps](#files-framey-keeps). Changing the channel installs nothing by itself.

**What is checked.** All downloads use `https`. A plugin from the Store must match the exact copy that was listed. An ordinary plugin update comes from the plugin's own GitHub project, and has no checksum to compare. Neither proves who made it. Only Fan Control's releases carry a signature that is checked. Framey's own updates do not.

## Settings

| Page | What is there |
|---|---|
| Updates | See above. |
| Decky plugins | Turns support for Decky plugins on or off. Off by default. See [Decky plugins](decky.md). |
| Advanced > Plugin tools | The detailed plugin list. |
| Advanced > Memory | How many plugins may run their background part at once, 1 to 3. |
| Advanced > Upkeep checks | Whether to look up if a plugin's project is still active. |
| Advanced > More settings | Whether safe mode and developer mode are on. |
| Help | Write a problem report, or see Framey's status. |

**Upkeep** shows one of these for each plugin: Archived, Unmaintained (declared), Recent activity, No recent activity, or Unknown. It is information only. An old project is not necessarily an abandoned one, and Framey never blocks a plugin because of it.

## When something goes wrong

| Problem | Try |
|---|---|
| A plugin stopped | Open its card, read the message, press **Try again**. |
| A plugin misbehaves after an update | **More > Go back a version**. |
| Everything is odd | **Settings > Help > Status**, then **Reload modules**. This restarts all plugins. |
| A card in Steam offers **Repair Framey** | Part of Framey is damaged, and the card says which. **Repair Framey** downloads the newest released Framey, which can be a different version from yours. **Use previous version** goes back to the copy you had. Your plugins and settings are kept either way. |
| Framey opened inside Steam, not in its own window | Framey says why. It tries its own window again by itself, when you press the icon later. |
| A plugin stops the window from opening | Use safe mode, below. |
| No icon on the bar | Wait a minute. If Steam's bar has changed, the icon moves to a free spot, or Framey opens inside Steam. Either way it says so. Otherwise restart the headset, then read the log, below. |
| "Framey's settings file is damaged" | Press **Fix it** in the Plugins tab. Plugins stay off until you do. The damaged file is kept beside the new one. |
| The window is gone after SteamVR restarted | Press the icon. The window does not open by itself. |

**Safe mode** starts Framey without any plugins, so you can turn off or remove the bad one. Over SSH or in a terminal:

```sh
touch ~/.config/framey/safe
systemctl --user restart framey.service
```

To leave safe mode, delete that file and restart the same way.

**The log:**

```sh
journalctl --user -u framey.service -n 100 --no-pager
```

**Reporting a problem.** Use **Settings > Help > Report a problem**, or **Report** on a plugin that failed. Framey writes a draft, and you can change anything in it. Nothing is sent until you send it on GitHub, where it is public. Send Framey problems here, not to Decky or a plugin's maker.

**If Framey is damaged.** On start it finishes or undoes an interrupted update, and brings back plugins that a cut-off install left in the older copy. If a file of its own is missing or damaged, it still starts and says so. If a complete older copy that really starts is there, it can go back to that by itself.

## Files Framey keeps

Your settings are in `~/.config/framey/`.

| File | Who writes it | What it is |
|---|---|---|
| `settings.json` | Framey | Which plugins are on, their order, your choices |
| `plugins/<id>/` | The plugin | That plugin's settings |
| `catalog.json`, `decky-catalog.json` | Framey | Saved store lists |
| `maint.json` | Framey | Saved upkeep answers |
| `decky-runtime.json` | Framey | Whether Decky support is on |
| `loader.json` | You | Extra settings, below |
| `developer` | You | If this file exists, developer mode is on. It can be empty. |
| `safe` | You | If this file exists, safe mode is on |

Elsewhere:

| Folder | What it is |
|---|---|
| `~/framey` | Framey, with plugins in `plugins/` |
| `~/framey.bak` | The Framey you had before the last update |
| `~/.local/share/framey/<id>` | A plugin's own files |
| `~/.local/state/framey/<id>` | A plugin's logs |
| `~/.local/share/framey/runtimes/decky` | Decky support, once turned on |

**`loader.json`** is a JSON object such as `{"channel": "stable"}`. The window cannot change it, on purpose: a plugin in the same page could press the same button.

| Key | Values (first is the default) | What it does |
|---|---|---|
| `channel` | `"stable"`, `"prerelease"` | Which versions to offer. `"prerelease"` also needs developer mode. |
| `file_roots` | `[]`, up to 8 folders | Extra folders plugins may offer in the file picker. They must be inside `/home/`, `/run/media/` or `/mnt/`, and not your whole home folder. |
| `trusted_input` | `"auto"`, `"off"`, `"require"` | Ignore presses made by scripts. `"auto"` starts after the first real press. |
| `isolation` | `false`, `true`, `"auto"` | Run Framey's page code apart from Steam's. Not checked on a headset. |

## Install by hand

The Framey App is easier and can repair a broken install. But its **Install / Update** always brings the released Framey. Used after these steps, for example to add Fan Control, it replaces this version with that one.

By hand, on a headset with Developer Mode on:

1. Copy this repository's branch `experimental` to `~/framey`. When you update later, leave its `plugins` and `store` folders alone.
2. Create `~/.config/systemd/user/framey.service`:

```ini
[Unit]
Description=Framey

[Service]
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 %h/framey/framey.py
Restart=always
RestartSec=5
Nice=19
CPUSchedulingPolicy=idle
CPUWeight=1
MemoryHigh=128M
MemoryMax=150M
KillMode=mixed
TimeoutStopSec=15

[Install]
WantedBy=default.target
```

3. Start it:

```sh
systemctl --user daemon-reload
systemctl --user enable --now framey.service
```

`%h` means your home folder. Leave it as it is. The memory lines are a ceiling for Framey and all plugin backends together, not what it normally uses.

## Remove Framey

If Fan Control is installed, use the App's **Remove**. It puts back Steam's own cooling first, which the steps below do not.

By hand:

```sh
systemctl --user disable --now framey.service
rm -r ~/.config/systemd/user/framey.service ~/framey
rm -rf ~/framey.bak ~/framey.bak.prev ~/framey.broken ~/framey.new ~/framey.next
rm -rf ~/.config/framey ~/.local/share/framey ~/.local/state/framey
```

The last line deletes every plugin's settings and files. Skip it to keep them.

## Privacy and safety

- **Plugins are trusted code.** A plugin can read your files and change what Steam shows. Framey keeps a crash in one plugin from stopping the others. That is not a sandbox, and it does not stop a harmful plugin.
- **Who Framey talks to.** GitHub, for the Store, updates and upkeep checks. Decky's public store, only when you open it. They see your IP address and what was asked for. Framey collects no statistics about you.
- **Reports and diagnostics** hide the private details Framey recognises. Read them before you share them.
- **Steam's debug port** (`127.0.0.1:8080`) is how Framey reaches Steam. Framey does not open it.

## Not checked yet

Automatic tests cover Framey's logic and its window in an ordinary browser. They cannot cover these on a real headset:

- Pressing everything with the Steam controllers, and reading it comfortably.
- `trusted_input` and `isolation` with real controller presses.
- The window returning when you press the icon after SteamVR restarted.
- The repair card, and Framey opening inside Steam after Steam has changed.
- Placing the window beside ordinary flat apps. It is placed beside Steam.
- Signed Fan Control updates from start to finish.
- Other SteamOS versions. Framey works through Steam's own pages, so a Steam update can break it.
