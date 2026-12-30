# Using Framey

New here? The [README](../README.md) covers installing Framey and adding your first plugin. This page is for everything after that.

[The window](#the-window) · [Plugins](#plugins) · [Store](#store) · [Updates](#updates) · [Settings](#settings) · [When something goes wrong](#when-something-goes-wrong) · [Files Framey keeps](#files-framey-keeps) · [Install by hand](#install-by-hand) · [Remove Framey](#remove-framey) · [Privacy and safety](#privacy-and-safety) · [Not checked yet](#not-checked-yet)

These pages describe the source they come with. The number under **Settings > Updates** is your version. If your window looks different, you have a different one.

## The window

Press the Framey icon on Steam's bottom bar to open or close it. The bar is there while Steam's menu is open, and Framey hides and comes back with that menu. It is made to open over a game too, but nobody has seen that work on a headset yet. A small dot on the icon means an update was found.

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
| Messages in Steam | Turns off the messages this plugin shows while Framey is closed. The switch is here once the plugin has sent one, and always in **More tools** under **More options**. |
| Remove | Takes it off. Its settings are kept unless you also choose **Delete its settings too**. A plugin can tidy up after itself only while it is on. If it had something to tidy up and could not, Framey says so. |

**Administrator rights.** A few plugins can do more with them, for example Battery Limit, which pauses the charging. The switch for that is on the plugin's card and above its page. It is off at first, and the orange words beside it say what the plugin does with it: it can change the system. Some plugins from the Decky Store have the switch too, and with it on they can do everything on this headset. Turn it off, and that stops at once. The first time, Framey needs your password: open the newest Framey App on your computer once and press **Install / Update**. Then the switch goes on by itself, and you are not asked again.

The same tools are always under **Settings > Advanced > Plugin tools**. Some words there:

- **Hide** removes a plugin's shortcut. It keeps running.
- **Freeze** keeps a plugin on its version. Update all and automatic checks skip it until you choose **Unfreeze**.
- **Repair** installs the same version again and keeps your settings.
- **Versions** lists other releases. Going back asks first, because settings changed by a newer version are not changed back.
- The **https:// link** field installs a plugin from a link to its `.zip`. The Store does the same, and shows what is inside first.

You can also add a plugin [from a file or a link](#a-plugin-from-a-file-or-a-link), with the Framey App's **Add plugin**, or by copying its folder to `~/framey/plugins/`. A plugin you copied says "Needs starting": pick it and press **Start**.

## Store

Pick a plugin to read about it, then **Install**. Framey shows who made it and asks once more. Then it says how far it is, such as "Downloading, 25%".

- **To stop an install,** press **Cancel** while it is shown. Nothing is changed then. Once the new files are going in, it is too late, and the button goes away.
- **Closing Framey or leaving the page does not stop it.**
- **If the headset is full,** Framey says so and changes nothing.
- **If a new version does not start,** you get back the version and settings you had. Other files it changed are not put back.

### A plugin from a file or a link

For a plugin that is not in the Store:

1. In the Store, press **File or link**, then choose:
   - **From a file:** a ZIP you downloaded or put on a memory card. Framey opens your Downloads folder and shows its folders and ZIP files. **Locations** also has the Desktop and a memory card, if they are there.
   - **From a link:** the `https://` link of the plugin's ZIP, or its project page on GitHub. If you copied a link and Framey may read the clipboard, the link is already filled in. Press **Look inside**.
2. Framey shows what is inside: name, version, who made it, what it brings and whether it fits this headset. Nothing is installed yet.
3. Press **Install**. If you have that plugin already, your settings stay, and **Go back a version** brings the old one back.

Framey opens only the file you pick, and your ZIP stays where it is. A project page on GitHub gives the newest state of the project, which may be newer than its last release. If it is not a plugin, or does not fit, Framey says why and changes nothing. A Decky plugin cannot be added this way yet: the page leads to the Decky Store. Nobody has checked such a plugin for you, so only add one from somebody you trust.

- **Who made it** is what the file says about itself. Anybody can write any name there. For a link, the title shows the address it comes from.
- **Replace** instead of **Update** means that the file is another plugin with the same internal name as one you have. It would take that plugin's place and get its settings.
- Some plugins are add-ons without a page. Framey says so, and another plugin uses them.

Good to know:

- The list comes from this project on GitHub and is refreshed when it is more than a day old. **Saved list** means you are seeing an older copy: press **Refresh** before installing. If the newest list cannot be read, you can install from the older copy for 30 days; the plugin itself still needs a connection. If **Refresh** cannot reach the list, the first Store page says **No connection**. You can still look at the plugins; installing has to wait until it is back.
- If GitHub refuses, or asks Framey to slow down, the Store waits before it asks again: 15 minutes, or as long as GitHub says, up to 7 days. **Refresh** cannot shorten that.
- A card shows the plugin's picture when it has one, and who made it. Pictures are loaded only for the cards you are looking at, and kept on the headset, 24 MB at most. In the Decky Store, open a plugin and press its picture to see it large.
- Being listed is not a safety check. It means the plugin is pinned to one exact copy, so what you install is what was listed.
- Hello and Starter are examples for people making plugins.
- **Fan Control** is part of Framey, but the Store cannot install it. It controls cooling and needs the headset's password once, so the [Framey App](https://github.com/chaosfox26/framey-app) installs it, from a signed release.
- A plugin from the Store is updated from the Store's list, not from its project. **Versions** and **Repair** do not apply to it.
- A plugin is called tested on a Steam Frame only when somebody recorded a test of that exact version. Today there are no such records.
- **Search > More filters** opens the full Store, with categories, sorting and other lists. **All details** opens it too. Pick the plugin there to see its permissions and tags. A list from a custom address can be made by anyone, and Framey does not check what is on it.

For plugins made for Decky Loader, see [Decky plugins](decky.md).

## Updates

**Plugins.** Press **Check for updates** at the bottom of the Plugins tab, then **Update 3**, or however many there are: one press updates all of them, wherever they came from. If one cannot be updated, the others still are, and the page says which one and why. Framey unpacks and checks the new version before it touches the old one. If the new one will not start, the old one is put back.

**Framey.** Go to **Settings > Updates**. The new version is tried before it replaces yours, then Framey restarts. Your Framey from before is kept, so you can go back to it. To read what is new, open **Versions and notes** there. To undo an update, choose **Roll back** on that page. If no copy of a newer version is kept, the page offers **Use Framey 1.0.1**, the version from before the new Framey. Your plugins and settings stay. Plugins made for the new Framey do not work there, nor does the page of the new Fan Control, so choose Stock in Fan Control first. Only the Framey App brings the new Framey back.

Framey looks for updates once a day, from the start. It only looks and tells you: nothing is installed until you press **Update**. The first look comes a few minutes after Framey started, and without internet Framey works the same. If you turned the look off before, or said no to it, it stays off.

Framey asks GitHub for the newest versions of itself and of your plugins, and sends nothing about you. As with every website, GitHub sees your internet address and what was asked for. Plugins from Decky's store are looked up at that store.

You can change this at any time in **Settings > Updates**:

- **Check every day** turns the look on or off. Off, Framey looks only when you ask.
- **Framey updates** and **Plugin updates** show a message when one is ready. They need the daily check. Everything found comes in one message, once for each version.
- A dot on Framey's button in Steam's bar and on its tile means something is ready. **Settings** shows how many. Turning the daily check off takes the dot away.
- Plugins from the Decky Store are looked up too, while Decky plugins are turned on. They are updated with the others.

**SteamOS and Steam.** Framey and your plugins are in your home folder, which a SteamOS update does not replace, so there is nothing to prepare or reinstall. If an update changes a part of Steam that Framey needs, Framey opens inside Steam where it can and says why. [After an update](steamos-updates.md) has the details.

One exception, for your headset's cooling: **Fan Control 1.0.2 or older** can leave the fan without control after a SteamOS update. Until you have a newer one, choose **Stock** in Fan Control before you update SteamOS. Version 1.0.3 is made to fix this. It passed with a pretend update and has not been through a real one.

**Test versions.** A test version of Framey has new things early, but it is tried less and can go wrong. To get them, turn on **Settings > Updates > Test versions** (on the second page), then check for updates. Turning it on or off installs nothing by itself, and your choice stays after an update. To go back, turn it off and check again: Framey offers the newest finished version, and asks first if that one is older than yours. Finished versions from before 1.0.2 cannot be put in this way; **Versions and notes** has the way back to those.

This is about Framey only. **Plugin test versions**, below it on the same page, does the same for plugins whose makers offer such versions. A plugin that went wrong goes back from its own list, with **Go back a version**.

**What is checked.** All downloads use `https`. A plugin from the Store must match the exact copy that was listed. An ordinary plugin update comes from the plugin's own GitHub project, and has no checksum to compare. Neither proves who made it. Only Fan Control's releases carry a signature that is checked. Framey's own updates do not.

## Settings

| Page | What is there |
|---|---|
| Updates | See above. |
| Decky plugins | Turns support for Decky plugins on or off. The first look at their list in the Store turns it on. See [Decky plugins](decky.md). |
| Advanced > Remote access | Whether computers in your network can sign in to this headset (SSH), which the Framey App needs. You can turn it on here. You turn it off in Steam, with **Enable Developer Mode**, which also ends remote desktop and Steam's other tools for developers. If something else turns it on, Framey says so when you next open its window. There is no message when it was turned on before you first opened Framey's window. |
| Advanced > Plugin tools | The detailed plugin list. |
| Advanced > Memory | How many plugins may run their background part at once, 1 to 3. |
| Advanced > Upkeep checks | Whether to look up if a plugin's project is still active. |
| Advanced > Start without plugins | See [When something goes wrong](#when-something-goes-wrong). |
| Advanced > Developer mode | More tools for people who make plugins. While it is on, **Developer tools** is right under it. It also lets every plugin use simple web links (http), where others on the way can read or change what comes through, and opens the Steam pages listed in its file to them. You do not need it to make a plugin. |
| Advanced > More settings | News about updates, and what the two switches do. |
| Help | Write a problem report, or see Framey's status. |

**Upkeep** shows one of these for each plugin: Archived, Unmaintained (declared), Recent activity, No recent activity, or Unknown. It is information only. An old project is not necessarily an abandoned one, and Framey never blocks a plugin because of it.

## When something goes wrong

| Problem | Try |
|---|---|
| A plugin stopped | Open its card, read the message, press **Try again**. |
| A plugin misbehaves after an update | **More > Go back a version**. |
| Everything is odd | **Settings > Help > Status**, then **Reload modules**. This restarts all plugins. |
| A card in Steam offers **Repair Framey** | Part of Framey is damaged, and the card says which. **Repair Framey** downloads the newest released Framey, which can be a different version from yours. **Use previous version** goes back to the copy you had, and **Use Framey 1.0.1** to the version from before the new Framey. Your plugins and settings are kept either way. |
| Framey does not react | Press its icon five times within ten seconds. A card in Steam then offers **Start without plugins**, because a plugin may be in the way. |
| Framey opened inside Steam, not in its own window | Framey says why. It tries its own window again by itself, when you press the icon later. |
| No icon on the bar | Wait a minute. If Steam's bar has changed, the icon moves to a free spot, or Framey opens inside Steam. Either way it says so. Otherwise restart the headset, then read the log, below. |
| "Framey's settings file is damaged" | Press **Fix it** in the Plugins tab. Plugins stay off until you do. The damaged file is kept beside the new one. |
| The window is gone after SteamVR restarted | Press the icon. The window does not open by itself. |

**Starting without plugins** (safe mode) lets you turn off or remove the one that is in the way. In the window: **Settings > Advanced > Start without plugins**. Framey starts again and no plugin runs. The first screen then has the button **Start plugins** to go back.

If the window does not open at all, do the same over SSH or in a terminal. Delete the file and restart again to go back:

```sh
touch ~/.config/framey/safe
systemctl --user restart framey.service
```

**The log:**

```sh
journalctl --user -u framey.service -n 100 --no-pager
```

**Reporting a problem.** Use **Settings > Help > Report a problem**, or **Report** on a plugin that failed. Framey writes a draft, and you can change anything in it. Nothing is sent until you send it on GitHub, where it is public. Send Framey problems here, not to Decky or a plugin's maker.

**If Framey is damaged.** On start it finishes or undoes an interrupted update, and brings back plugins that a cut-off install left in the older copy. If a file of its own is missing or damaged, it still starts, and the repair card names the file within a few seconds. Plugins are not blamed for it: their programs wait until Framey is repaired. If a complete older copy that really starts is there, it can go back to that by itself.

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
| `developer` | You, or the switch | If this file exists, developer mode is on. It can be empty. Turned off in the window, a file with something in it is kept as `developer.off`. |
| `ran-a-minute` | Framey | Shows that the new Framey has worked here, so it never goes back to 1.0.1 by itself |
| `safe` | You, or the switch | If this file exists, Framey starts without plugins |

Elsewhere:

| Folder | What it is |
|---|---|
| `~/framey` | Framey, with plugins in `plugins/` |
| `~/framey.bak` | The Framey you had before the last update |
| `~/.local/share/framey/<id>` | A plugin's own files |
| `~/.local/state/framey/<id>` | A plugin's logs |
| `~/.local/state/framey/.store-pictures` | Pictures from the Store, 24 MB at most. You can delete it. |
| `~/.local/state/framey/.decky-icons` | The icons of your Decky plugins, one small picture each. You can delete it. |
| `~/.local/share/framey/runtimes/decky` | Decky support, once turned on |

**`loader.json`** is a JSON object such as `{"channel": "stable"}`. The window cannot change it, on purpose: a plugin in the same page could press the same button.

| Key | Values (first is the default) | What it does |
|---|---|---|
| `channel` | `"stable"`, `"prerelease"` | Which versions to offer, for plugins and for Framey. `"prerelease"` also needs developer mode. For Framey alone, use **Settings > Updates > Test versions**. |
| `file_roots` | `[]`, up to 8 folders | Extra folders plugins may offer in the file picker. They must be inside `/home/`, `/run/media/` or `/mnt/`, and not your whole home folder. |
| `trusted_input` | `"auto"`, `"off"`, `"require"` | Ignore presses made by scripts. `"auto"` starts after the first real press. |
| `isolation` | `false`, `true`, `"auto"` | Run Framey's page code apart from Steam's. Not checked on a headset. |
| `log_level` | `"debug"`, `"info"`, `"warning"`, `"error"` | The least important lines that plugins' logs keep. It is used from the next start of Framey. |

If a value here is wrong, Framey still starts, uses the usual value and says so on the Plugins page.

**Plugins on another disk.** Framey's plugins may be somewhere else as a whole. Move the folder `~/framey/plugins` there and put a link with the same name in its old place. The new place must not be inside `~/framey`: every update replaces that folder, so Framey does not update while your plugins are in it. Updates from Framey leave the link and the plugins alone. While the disk is away Framey still starts, and says where the folder should be. Connect the disk before you press **Install / Update** in the Framey App 1.0.1 or older: those versions lose the link while the disk is away. Your plugins are still on the disk then; make the link again.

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
ExecStartPre=-/bin/sh -c "if [ ! -e %h/framey/.git ] && ! python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' %h/framey/framey.py 2>/dev/null; then s=%h/framey.next; for c in %h/framey.bak %h/framey.bak.prev; do if ! python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' $$s/framey.py 2>/dev/null; then s=$$c; fi; done; if python3 -c 'import ast,sys;sys.exit(not ast.parse(open(sys.argv[1]).read()).body)' $$s/framey.py 2>/dev/null; then if [ -e %h/framey.broken ] || [ -L %h/framey.broken ]; then { k=$$(mktemp -d %h/framey.kept-XXXXXXXX) && mv %h/framey.broken $$k/; } || mv -T %h/framey.broken $$(mktemp -u %h/framey.kept-XXXXXXXX) || exit 1; fi; for k in plugins store; do if [ -e %h/framey/$$k ] || [ -L %h/framey/$$k ]; then [ -e $$s/$$k ] || [ -L $$s/$$k ] || mv %h/framey/$$k $$s/$$k; fi; done; if [ -e %h/framey ]; then mv %h/framey %h/framey.broken || exit 1; fi; mv $$s %h/framey; fi; fi"
ExecStart=/usr/bin/python3 %h/framey/framey.py
Restart=always
RestartSec=5
Nice=19
CPUSchedulingPolicy=idle
CPUWeight=1
MemoryHigh=128M
MemoryMax=150M
OOMPolicy=continue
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

`%h` means your home folder. Leave it as it is. The long line that starts with `ExecStartPre` is one line. If Framey's main file is damaged, it puts the copy from before the last update back, with your plugins. The memory lines are a ceiling for Framey and all plugin backends together, not what it normally uses.

## Remove Framey

If Fan Control is installed, use the App's **Remove**. It puts back Steam's own cooling first, which the steps below do not.

By hand:

```sh
systemctl --user disable --now framey.service
python3 -I -B ~/framey/fy_admin.py leave
rm -r ~/.config/systemd/user/framey.service ~/framey
rm -rf ~/framey.bak ~/framey.bak.prev ~/framey.broken ~/framey.new ~/framey.next
rm -rf ~/.config/framey ~/.local/share/framey ~/.local/state/framey
```

The second line takes away the part for administrator rights, with every plugin that has such rights and the settings of those plugins. Without that part it does nothing. If it says that something went wrong, run it again before you delete the folders: afterwards only the App's **Remove** can do it.

The last line deletes the settings and files of all other plugins. Skip it to keep them.

Folders called `~/framey.kept-` and eight more characters are older copies that were set aside. Plugins can be in them, so look inside before you delete them.

## Privacy and safety

- **Plugins are trusted code.** A plugin can read your files and change what Steam shows. Framey keeps a crash in one plugin from stopping the others. That is not a sandbox, and it does not stop a harmful plugin.
- **Who Framey talks to.** GitHub, for the Store, updates and upkeep checks. Decky's public store, when you open it, and in the daily look for updates while Decky plugins are on and you have one from there. The pictures on Store cards come from the same places: GitHub (`raw.githubusercontent.com`) for Framey's list, and Decky's own file server (`cdn.tzatzikiweeb.moe`) for Decky's. They see your IP address, that Framey asks, and which file was asked for, so also which cards you looked at. Nothing else is sent, and a picture is not asked for again while it is saved on the headset. Framey collects no statistics about you.
- **Reports and diagnostics** hide the private details Framey recognises. Read them before you share them.
- **Steam's debug port** (`127.0.0.1:8080`) is how Framey reaches Steam. Framey does not open it.

## Not checked yet

Automatic tests cover Framey's logic and its window in an ordinary browser. They cannot cover these on a real headset:

- Pressing everything with the Steam controllers, and reading it comfortably.
- `trusted_input` and `isolation` with real controller presses.
- The window returning when you press the icon after SteamVR restarted.
- The repair card, and Framey opening inside Steam after Steam has changed.
- Opening Framey over a running game, flat or VR. It is placed beside Steam's window, or above Steam's bar if SteamVR has no such window, never beside the game's own.
- Signed Fan Control updates from start to finish.
- Other SteamOS versions. Framey works through Steam's own pages, so a Steam update can break it.
