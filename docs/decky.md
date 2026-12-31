# Decky plugins

Framey can run some plugins made for [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader). Most were made for the Steam Deck, so today expect a mixed result. Framey's own plugins come first; support for these is fetched only when you open their list.

Framey is independent of Decky Loader and is not affiliated with or endorsed by it.

[Try one](#try-one) · [What to expect](#what-to-expect) · [What works in a converted plugin](#what-works-in-a-converted-plugin) · [Convert a ZIP yourself](#convert-a-zip-yourself) · [Port your own plugin](#port-your-own-plugin)

## Try one

1. Open the **Store** and press **Decky plugins**, the last row of its first page. The first time, Framey downloads its Decky support by itself, which can take a minute. "Decky support is not available for download yet" means what it says: nothing is wrong with your headset.
2. Pick a plugin. Its card says what is known about it.
3. Press **Install**.

It then appears under **Plugins** like any other. **All details** on the card has older versions, the checksum, and **See what it needs**, which downloads the package and looks inside without running it.

**Settings > Decky plugins** turns these plugins off and keeps them installed. The same goes for **Remove support package**: the plugins you kept start again only after you press **Turn on**. While you have none, Framey does not load its Decky support, so it takes no memory.

"Installed" means Framey accepted the package and its background part started. It does not mean every button works.

If a plugin takes more than a second to start or to answer, its page says so. If the start then fails, the page says why.

**To get another version**, open the plugin in the Decky Store again. Its card offers **Update** when a newer one is out, and any older one is under **All details > Version**. **Update** under **Plugins** brings the newer one too, together with all other updates. If the plugin has another maker than before, or now needs a program from elsewhere that you did not agree to, Framey asks you first. Your settings stay, and Framey keeps the version you had, so that you can go back under **Plugins**. If the new one does not start, the former version and its settings come back by themselves. Other files that the plugin changed do not. A plugin you installed with an older Framey gets the newer Framey's own files by itself; the plugin's files stay as they are.

### Another list of Decky plugins

The Decky Store can show another list than Decky's ordinary one. Press **Filters** there:

- **Decky's test list:** choose **Source > Decky Store Testing**. Its plugins are not finished yet and may not work. You do not need developer mode.
- **Somebody's own list:** on the second page of **Filters**, press **Custom catalog URL**, type the address and press **Apply source**. The address has to begin with `https://`, be open to everybody on the internet, and lead to a list in the format of Decky's store. Anyone can make such a list, and Framey does not check what is on it.

**Back to Decky's own list** stands on the list's own page, and under **Filters**. Where there is little room it says only **Decky's list**. Your choice stays after a restart, and the title says which list you see, for example **Decky: Testing**. If an address does not answer or has no such list, the page says so.

A plugin is updated only from the list it came from. If that list cannot be reached, the plugin stays as it is. What Framey says about plugins that it has read counts for Decky's ordinary list only. For any other list the card says that nobody has checked the plugin.

Please report problems to [Framey](https://github.com/chaosfox26/framey/issues), not to Decky or the plugin's author.

## What to expect

Framey refuses a package before running anything if it:

- needs a program made for PC processors, as far as Framey can see. A program made for the headset's processor (ARM64) comes in, a few PC programs are replaced (see below), and a few PC parts that a plugin works without stay off,
- fetches files that are not programs for this headset, such as Windows programs, or names more than three programs to fetch,
- seems to change Steam's own pages from its Python part, because Framey cannot ask you about that yet, or
- is over 100 MB, over 150 MB when unpacked, has more than 2,000 files or a page of over 5 MB, or has unusual paths or links.

Before you change to another version, and before a check that downloads more than 5 MB, the page says how large the download is and how much space is free. A running install or check shows how far it is and can be stopped, also after you left the page and came back. Framey stops if the headset would be left with less than 200 MB, and keeps nothing of a download that failed.

For some plugins there is something you should know first, for example a part that cannot work here. Then the plugin's page in the Decky Store says it before you install it, and its page under Plugins keeps saying it.

Some plugins need a program from elsewhere, such as `rclone` for cloud saves. Framey fetches it only after you said yes. The question names each program, where it comes from and how large it is, or that its size is not known. Then Framey checks that it is exactly the file that was named, by its fingerprint, and otherwise keeps nothing. Such a program can read and change your files, as you can. It runs as administrator only while the plugin does (see [Administrator rights](#administrator-rights)), and it goes when you remove the plugin.

Such a program shares the memory that Framey and all plugins have together. Linux would end Framey itself at 150 MB, so what a fetched program takes counts in full: another plugin may have to wait until it is done, or rest meanwhile. If all together would pass 145 MB, Framey ends the program and its log says so. The plugin and Framey go on. We measured `rclone` in our test room with made-up files. With 200 small files it took up to 23 MB, about 77 MB together with Framey and its plugin. With eight large files it took 71 MB, about 125 MB together. Those are the limits that Framey sets for `rclone`; a real cloud may need more or less.

Framey finds programs and changes to Steam's pages by reading the package's files. A plugin that hides them is not found, so install only what you trust.

A plugin may run scripts of its own, and **All details** says so. That means files its package marks as programs, and scripts for an interpreter of the system, such as `/bin/sh`. They run as you, or as administrator while the plugin does. Framey gives this right only during the install, to the files it has just checked. A script that arrives later does not get it. If the plugin changes one of the checked scripts afterwards, that script keeps the right: the plugin runs as you too and could give it the right itself.

### Administrator rights

Some Decky plugins ask for administrator rights, with the word `root` in their `plugin.json`. Installing one is an ordinary install and gives none. The plugin's card then has the switch **Administrator rights**, off at first, with an orange warning.

- **Off:** the plugin runs as you do. Some work fully that way, some only in part, and some do not start. Then the card says that the plugin stopped and may need these rights.
- **On:** its whole Python part runs as administrator, as Decky Loader runs it, with every program it starts. **It can then do everything on this headset, also change the system.** Framey sets no limits for it but one: 1 GB of memory, so that a fault cannot take all of it.
- **Off again,** plugin off, **Remove** and removing Framey stop that part at once. An update leaves the switch as it is.
- **What it changed in the system can stay,** a file in `/etc` for example. A plugin that tidies up when it is removed can do that only while the switch is on. So remove it first, and do not turn the switch off before.
- **Files it makes in your own folders** while the switch is on belong to the administrator and stay so. With the switch off, the plugin may not be able to change them, and neither may you. Decky Loader does the same.
- **Its settings and data come along** when you turn the switch, however large, as long as there is free space. If they cannot come back, the switch goes off all the same, the plugin goes on with its older ones, and the card says so. The newer ones are kept and count again when you turn the switch on, unless some were changed meanwhile: then those written last count. Links among them come back to you, but are not taken along when you turn the switch on.
- **Where they lie** while it is on: `/var/lib/framey-admin/room/kept/`. That folder is on the headset's large disk, where SteamOS keeps its own large folders.
- **The first time** Framey needs your password, once, in the Framey App on your computer.
- **Only the newest version** in Decky's ordinary store can have the rights. For an older one, the switch says that it cannot be done. A plugin from Decky's test list or from somebody's own list has no switch, and its card says why.

Nobody has tried these plugins as administrator on a Steam Frame yet. We read them, and the Decky Store says for each what to expect.

### What we tried

On 28 December 2026 the Decky Store had 121 plugins. We tried each one once, three of them a day later, in a closed test room with a stand-in for Steam and without internet, sound or Bluetooth:

| Plugins | What happened |
|---|---|
| 7 | Every step passed |
| 15 | Its page opens, but something it asks for is missing |
| 14 | Needs internet, sound, Bluetooth or a program that the test room does not have |
| 35 | Stops, or cannot do its work, without Steam's own pages |
| 50 | Not let in then: asks for administrator rights, brings or fetches a program, or is held back for now. Those that only ask for administrator rights come in since 30 December |

This says how far they get, not that they are useful. Nobody has yet confirmed one working fully on a Steam Frame.

These things do not work in any converted plugin today:

- Changing Steam's own pages, such as adding a badge to a game in the library.
- Reading Steam's internal data, or finding out which game is running.
- Working before you first open the plugin. Its page starts when you open it.
- Steam Deck hardware, such as its fan, power limits and screen settings.

**What is contacted.** Opening the Decky Store reads [its public list](https://plugins.deckbrew.xyz/plugins), or the test list (`testing.deckbrew.xyz`) or the address you typed, if you chose that. The daily look for updates asks the lists that your plugins came from. The pictures of the plugins you are looking at come from Decky's file server, `cdn.tzatzikiweeb.moe`, and from nowhere else. Installing one, or looking what it needs, downloads that one version, and checks it against the list's SHA-256. Framey says it is Framey, does not send download counts, and waits when the server asks it to slow down.

## What works in a converted plugin

For plugin makers. Framey does not include Decky, React or Decky's controls. It has its own small stand-ins, which cover part of what Decky offers.

| Area | Works | Does not |
|---|---|---|
| Drawing | Function and class components, common hooks, context, refs, error boundaries | `lazy`, `Suspense` |
| Controls | Panel sections, buttons, fields, toggles, sliders, dropdowns, text fields, dialogs, the colour chooser, menus with groups and lines, carousels, pages with a side menu, tabs, progress bars, reorderable lists, a title bar of its own | `fnUpdateArrows` and `fnDoesItemTakeFocus` of a carousel |
| Controller buttons | `onSecondaryButton`, `onOptionsButton`, `onMenuButton` and `onCancel`, by name behind a small ••• button at the control that is pointed at. It does not cover anything else that can be pressed, except a part that hears presses only through its own `addEventListener`; where small controls leave no room for it, a right click or the menu key opens the same list; also what `actionDescriptionMap` names. Escape is B, the arrow keys are the direction pad | A press on the controller itself. `onButtonDown` without a description |
| Calls | `call` and `callable`, for as long as they take; the older `serverAPI` calls. Eight are answered at a time, the others wait for their turn | More than 64 that each take over five seconds, at once. When a page closes, all that still wait are sent together, and Framey takes 24 calls of a plugin at a time: the rest is refused, and the closed page does not hear of it |
| Events | Any name, capitals included, with several values, up to 768 KiB each. More than 100 a second wait for their turn | Larger ones. In a call `emit` raises an error that says so; in the plugin's own work it returns `False` and the log names the event |
| Pages | Your own routes, in a Framey dialog | Steam's routes and page patches |
| Notifications | Text and up to three buttons | Custom content, icons, sounds |
| Downloads | `fetchNoCors` to public `https` addresses, up to 512 KiB | Home-network addresses. A larger reply is an error, never a cut-off file |
| Pictures | PNG files packed in the plugin: 64 of them, 256 KiB each, 512 KiB in all. Others are large files, see the next row | Packed CSS files |
| Large files | Pictures, sound, films and fonts of any size, from the plugin's own folders, and from public `https` addresses through `getExternalResourceURL` | In a plugin without a Python part, or with several script files. Home-network addresses |
| Several script files | `.js` files under `dist/`: 64 of them, 2 MiB each, 8 MiB in all | Packages loaded by name, or from the web |
| Files | `openFilePicker`: a file or folder anywhere you can read, file types, hidden files, a pattern. With a function as its filter, a file that does not suit is asked for again. A plugin inside Steam brings Framey's window up with the question | Keys, browser profiles, Steam's sign-in files and Framey's own files are not listed |
| Its own icon | A drawing (`svg`) of plain shapes, once its page has been opened. It then stands in the list of plugins | Pictures and letters as icons, colour gradients, animation |
| Python | `decky` paths, logger, events, settings; `_main`, `_unload`, `_uninstall` and the other hooks; moving old settings; administrator rights, while their switch is on | |

A plugin that uses something missing says which feature it needed.

- **Long jobs.** A download or scan goes on when the page is closed, and Framey does not rest the plugin meanwhile. If the plugin is turned off or removed, its jobs end.
- **Large files** come from the plugin's own Python part, piece by piece, so a film is never held in memory whole. Eight of them at once took about 7 MB of the 120 MB that all plugins share. While one is being read, Framey counts the plugin as at work and does not rest it to make room for another. Its page waits for that part to start, and says so when it takes longer than a second. An address from `getExternalResourceURL` ends when that part stops, so ask for it again when the page opens.
- **Between uses.** The Python part starts when you first open the plugin, then keeps running. When Framey needs [room for another plugin](plugins.md#worker-limits), it may stop one and start it again later. Plugins with jobs of their own, such as a timer, a thread or a `_main` that never ends, are stopped last.
- **A plugin's own code in Steam's windows.** Some plugins, such as those for themes, run code of their own in Steam's windows. Framey asks you about that separately, when the plugin first needs it, and its card has a button to take the yes back. Framey cannot see or undo what such code does, and it can reach your login. What it changed stays until the headset restarts.
- **Objects on Steam's window.** A plugin that runs in Steam's pages and puts an object of its own on Steam's window keeps its hidden frame in memory until Steam restarts, also after it is turned off: about half a megabyte, plus whatever the plugin itself holds. Putting it there again under the same name does not add to that, but one more object each time does. So take away in `onDismount` what you put there.
- **One built-in fix.** Storage Cleaner's delete function has a known fault. Framey replaces it, only in the exact version it recognises. The original file is not changed.
- **Original files** stay under `vendor/decky` in the plugin's folder, with their licences. `decky-provenance.json` records where they came from and the checksum of each file.

## Convert a ZIP yourself

From a copy of this repository's branch `experimental`, with the SHA-256 the store shows for that version:

```sh
python3 tools/framey_decky.py inspect plugin.zip --sha256 HASH
python3 tools/framey_decky.py import plugin.zip --sha256 HASH --id my-plugin --output my-plugin
```

Get that copy [with Git](developer-quickstart.md#1-copy-the-example). The ZIP that GitHub offers leaves Decky support out, and the tool then says so.

`inspect` never runs the plugin. `import` writes a Framey plugin into a new folder. The same refusals apply. Copy that folder to `~/framey/plugins/` as in the [quickstart](developer-quickstart.md#3-put-it-on-the-headset). It needs Decky support turned on.

## Port your own plugin

A real port works better than a converted package, and it does not need Decky support turned on. You write Framey's page and backend, and move your logic across.

| In Decky | In Framey |
|---|---|
| `definePlugin` and React | `Framey.register` once, with [`api.ui`](plugins.md#controls-and-trusted-input) |
| `call`, `callable` | `api.call(method, arg)` to one `call(method, arg)` in `backend.py` |
| `decky.emit`, `addEventListener` | `fy.events.emit`, `api.events.on` |
| `SettingsManager`, `DECKY_PLUGIN_*_DIR` | `fy.settings`, `fy.dirs` |
| `_main`, `_unload`, `_uninstall`, `_migration` | `startup`, `unload`, `uninstall`, `migrate` |
| `toaster` | `api.notify` inside Framey, [`api.steam.notify`](plugins.md#messages-in-steam) while Framey is closed |
| `Navigation` to a game, the library, downloads or settings | [`api.steam.open`](plugins.md#places-in-steam), after a press |
| `openFilePicker` | [`api.files.choose`](plugins.md#files-and-folders-anywhere) |
| `useQuickAccessVisible` | `api.visible`, `api.onVisible` |
| `plugin.json` flags, `package.json` | Framey's [`plugin.json`](plugins.md#pluginjson) |

When `_main` fails, the error is in the plugin's log and its other functions go on. `_main` runs again the next time the plugin starts.

Two differences to plan for: a backend starts on its first call and stops after two quiet minutes unless you set `keepalive`, and it has administrator rights only if Framey offers a [switch](plugins.md#administrator-rights) for them.

Keep the original licence and credits.

### The small helper

[`compat/decky-source.js`](../compat/decky-source.js) gives your ported page `call`, `callable`, `addEventListener` and `removeEventListener` in the shape you know. Paste it above your own code in `main.js`. [The Check-ins example](../examples/decky-style) does this with a small build script.

```js
const api = Framey.register({ render(box) { box.textContent = "Ready"; } });
const decky = createDeckySourceAdapter(api);
const read = decky.callable("read");
decky.addEventListener("changed", value => api.log("info", "Changed"));
```

- `call(method, ...args)` sends your arguments as one list: `api.call(method, args)`. Unpack and check it in `backend.py`.
- An answer with `error` becomes a rejected promise. Its `code` is kept.
- To send an event with several values, emit a list: `fy.events.emit("changed", [value, revision])`.
- `addEventListener` gives back the function you passed, not a way to unsubscribe. Use `removeEventListener`.
- `definePlugin` only returns your function. It does not draw anything or call `onDismount`.
- Stopping the plugin removes the listeners and rejects waiting calls with the code `adapter_disposed`.

It covers nothing else: no React, no Decky controls and no `serverAPI`.
