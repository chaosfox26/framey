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

**To get another version**, press the dots on the plugin's page and then **Versions**, as for [every plugin](using.md#another-version-of-a-plugin). An older one stays until you press **Let it update**. The Decky Store has them too: open the plugin there again. Its card offers **Update** when a newer one is out, and any older one is under **All details > Version**. **Update** under **Plugins** brings the newer one too, together with all other updates. If the plugin has another maker than before, or now needs a program from elsewhere that you did not agree to, Framey asks you first. Your settings stay, and Framey keeps the version you had, so that you can go back under **Plugins**. If the new one does not start, the former version and its settings come back by themselves. Other files that the plugin changed do not. A plugin you installed with an older Framey gets the newer Framey's own files by itself; the plugin's files stay as they are.

### Another list of Decky plugins

The Decky Store can show another list than Decky's ordinary one. Press **Filters** there:

- **Decky's test list:** choose **Source > Decky Store Testing**. Its plugins are not finished yet and may not work. You do not need developer mode.
- **Somebody's own list:** under **Filters**, press **Custom catalog URL**, type the address and press **Apply source**. The address has to begin with `https://`, be open to everybody on the internet, and lead to a list in the format of Decky's store. Anyone can make such a list, and Framey does not check what is on it.

**Back to Decky's own list** stands on the list's own page, and under **Filters**. Where there is little room it says only **Decky's list**. Your choice stays after a restart, and the title says which list you see, for example **Decky: Testing**. If an address does not answer or has no such list, the page says so.

A plugin is updated only from the list it came from. If that list cannot be reached, the plugin stays as it is. What Framey says about plugins that it has read counts for Decky's ordinary list only. For any other list the card says that nobody has checked the plugin.

Please report problems to [Framey](https://github.com/chaosfox26/framey/issues), not to Decky or the plugin's author.

## What to expect

Framey refuses a package before running anything if it:

- needs a program made for PC processors, as far as Framey can see. A program made for the headset's processor (ARM64) comes in, a few PC programs are replaced or translated (see below), and a few PC parts that a plugin works without stay off,
- fetches files that are not programs for this headset, such as Windows programs, unless they are files for PC games that we know (see below), or names more than three programs to fetch,
- seems to change Steam's own pages from its Python part, because Framey cannot ask you about that yet, or
- is over 100 MB, over 150 MB when unpacked, has more than 2,000 files or a page of over 5 MB, or has unusual paths or links.

Before you change to another version, and before a check that downloads more than 5 MB, the page says how large the download is and how much space is free. A running install or check shows how far it is and can be stopped, also after you left the page and came back. Framey stops if the headset would be left with less than 200 MB, and keeps nothing of a download that failed.

For some plugins there is something you should know first, for example a part that cannot work here. Then the plugin's page in the Decky Store says it before you install it, and its page under Plugins keeps saying it.

Some plugins need a program from elsewhere, such as `rclone` for cloud saves. Framey fetches it only after you said yes. The question names each program, where it comes from and how large it is, or that its size is not known. Then Framey checks that it is exactly the file that was named, by its fingerprint, and otherwise keeps nothing. Such a program can read and change your files, as you can. It runs as administrator only while the plugin does (see [Administrator rights](#administrator-rights)), and it goes when you remove the plugin.

Such a program shares the memory that Framey and all plugins have together. Linux would end Framey itself at 150 MB, so what a fetched program takes counts in full: another plugin may have to wait until it is done, or rest meanwhile. If all together would pass 145 MB, Framey ends the program and its log says so. The plugin and Framey go on. We measured `rclone` in our test room with made-up files. With 200 small files it took up to 23 MB, about 77 MB together with Framey and its plugin. With eight large files it took 71 MB, about 125 MB together. Those are the limits that Framey sets for `rclone`; a real cloud may need more or less.

**Files for PC games.** Decky-Framegen and LetMeReShade bring files that go into the folder of a PC game. The headset itself never starts them. We tried both with a made-up game. Nobody has seen them in a real game on this headset. Some of the game's own files may go in the process, for example `dxgi.dll`. Steam brings them back when you let it check the game's files. Both also need something under the game's Launch Options, and a game may not start when that is left there after the files are gone. So take the plugin out of each game before you remove it. A plugin cannot change a game's launch options in Framey. So LetMeReShade's button **Patch** puts its files into the game and then shows an error. Open the game's properties in Steam and type this under Launch Options, with the name you chose in place of `dxgi`: `WINEDLLOVERRIDES="d3dcompiler_47=n;dxgi=n,b" %command%`. Delete it there when you take ReShade out of the game. LetMeReShade leaves only `ReShadePreset.ini` behind, with your settings.

Decky-Framegen asks everybody to paste its command there by hand, and it runs at every start of the game. To take it out, press **Copy Unpatch Command**, paste that in the same place, start the game twice, delete the command and let Steam check the game's files. Starting it once is not enough: some of its files would stay. And do not leave that command there, because it takes files of the game's own away at every start. Only then press **Remove OptiScaler Mod**.

We know these files by their fingerprints, so a new version of these plugins has to be looked at first.

**Translated programs.** Controller Tools, Decky Localsend, DeckyFileServer, MicroSDeck, Syncthing and Wine Cellar bring a program that their makers offer for PC processors only. Framey lets the headset translate it while it runs, with FEX, the translator that Steam itself brings for PC games. The plugin's page says so before you install the version we looked at. After an update to a newer one its card under Plugins still says it. There is nothing to switch on. A translated program starts about a second later, takes more memory and some more battery than one made for the headset. It gets no more rights than any other, and it stops with its plugin. If Steam's translator is not on your headset, Framey does not install the plugin and says why; Steam brings it when a game needs it. As soon as a maker offers a program for the headset (ARM64), that one is used instead. We tried these six in our test room with made-up files, not yet on a headset.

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
| 50 | Not let in then: asks for administrator rights, brings or fetches a program, or is held back for now. Those that only ask for administrator rights come in since 30 December, and the six with a translated program and two for PC games since 31 December |

This says how far they get, not that they are useful. Nobody has yet confirmed one working fully on a Steam Frame.

These things do not work in any converted plugin today:

- Changing Steam's own pages, such as adding a badge to a game in the library.
- Reading Steam's internal data, or finding out which game is running already. While its page is open, a plugin hears when a game starts and ends.
- Working before you first open the plugin. Its page starts when you open it.
- Steam Deck hardware, such as its fan, power limits and screen settings.

**What is contacted.** Opening the Decky Store reads [its public list](https://plugins.deckbrew.xyz/plugins), or the test list (`testing.deckbrew.xyz`) or the address you typed, if you chose that. The daily look for updates asks the lists that your plugins came from. The pictures of the plugins you are looking at come from Decky's file server, `cdn.tzatzikiweeb.moe`, and from nowhere else. Installing one, or looking what it needs, downloads that one version, and checks it against the list's SHA-256. Framey says it is Framey, does not send download counts, and waits when the server asks it to slow down.

## What works in a converted plugin

For plugin makers. Framey does not include Decky, React or Decky's controls. It has its own small stand-ins, which cover part of what Decky offers.

| Area | Works | Does not |
|---|---|---|
| Drawing | Function and class components, the hooks, context, refs, error boundaries, `memo`, `lazy`, `Suspense` and `use`, and `useActionState` and `useOptimistic`. Only the part that changed is drawn again. `startTransition` and `useTransition` draw at once | Drawing on a server, and a form that takes an `action` |
| Controls | Panel sections, buttons, fields, toggles, sliders with marks, reset and typed numbers, dropdowns with groups, text fields that can be emptied and say what does not fit, dialogs, the colour chooser, menus with groups and lines, carousels, pages with a side menu, tabs, progress bars, reorderable lists with buttons of your own in each row (`interactables`), a title bar of its own | `fnUpdateArrows` and `fnDoesItemTakeFocus` of a carousel |
| Controller buttons | `onSecondaryButton` (X), `onOptionsButton` (Y), `onMenuButton`, `onCancel` and `onButtonDown`, for the part that is marked or the nearest one around it. On a keyboard X, Y, M (menu) and V (view) are those buttons, Escape is B, Enter is A, Page Up and Page Down are the shoulder buttons and the arrow keys the direction pad. While the keys or the stick are used, a line under the window names them with your words: `onOKActionDescription`, `onSecondaryActionDescription` and so on, or `actionDescriptionMap`. Give every button words, because one without them is not named there. For the pointer the same actions stand by name behind a small ••• button at the part that is pointed at. It covers nothing else that can be pressed, except a part that hears presses only through its own `addEventListener`; where there is no room for it, a right click or the menu key opens the same list. The lines of a menu and the `footer` of a tab have them too: a menu shows the small button at each line that has actions, and stays open until you close it | Whether the Steam Frame's own controllers send these buttons to Framey's window has not been tried yet. `onButtonDown` without words is not in the ••• list. In a menu, B only closes it |
| Calls | `call` and `callable`, for as long as they take; the older `serverAPI` calls. Eight are answered at a time, the others wait for their turn | More than 64 that each take over five seconds, at once. When a page closes, all that still wait are sent together, and Framey takes 24 calls of a plugin at a time: the rest is refused, and the closed page does not hear of it |
| Events | Any name, capitals included, with several values, up to 768 KiB each. More than 100 a second wait for their turn | Larger ones. In a call `emit` raises an error that says so; in the plugin's own work it returns `False` and the log names the event |
| Pages | Your own routes, in a Framey dialog. A plugin that runs inside Steam: also as a page of Steam's, see below the table | Steam's routes and page patches, outside of Steam |
| Notifications | Inside Steam it is one of Steam's own: `title`, `body`, `subtext`, `logo` or `icon` as its picture, `onClick`, `duration`, `playSound`, `sound` and `showToast`, and it stays in Steam's list. In Framey's window: text, the picture and up to three buttons, and the message stands in Steam's list too | Custom content, buttons inside the text of one of Steam's messages, a picture from a web address, `critical`, `expiration` |
| Downloads | `fetchNoCors` to public `https` and `http` addresses, up to 128 MB (text and JSON 32 MB), any ordinary method, also piece by piece through `body` | Home-network addresses, and a redirect from `https` to `http`. An answer that is larger or breaks off is an error, never a cut-off file |
| Its own programs | A page may ask a program of its own plugin that listens on this headset: `fetch("http://localhost:PORT/…")` and `new WebSocket("ws://localhost:PORT/…")`, also with `127.0.0.1`. The port must be one on which the plugin's Python part, or a program it started, listens. The program sees the page as `https://steamloopback.host`, as under Decky. Sixteen connections at once | Ports of Steam, Framey, other plugins or other programs. `https`, `EventSource`, `XMLHttpRequest`, and addresses in `src`. Cookies |
| Its own files | Pictures, sound, films, fonts, styles and data of any size, from the plugin's folder and its data folder: imported, in `src`, in a style, or with `fetch`. No Python part is needed | In a plugin with several script files, other than small PNG pictures in `src`. Scripts inside an SVG |
| Files from the web | Pictures, sound and films from public `https` addresses, through `getExternalResourceURL` | Home-network addresses |
| Several script files | `.js` files under `dist/`: 64 of them, 2 MiB each, 8 MiB in all | Packages loaded by name, or from the web |
| Files | `openFilePicker`: a file or folder anywhere you can read, file types, hidden files, a pattern. With a function as its filter, a file that does not suit is asked for again. A plugin inside Steam brings Framey's window up with the question | Keys, browser profiles, Steam's sign-in files and Framey's own files are not listed |
| Its own icon | In the list of plugins from the installation on, when the plugin's text says how it looks, as with `react-icons` or a drawing (`svg`) of its own. Otherwise once its page has been opened. Shapes, colour gradients, masks and pictures of the plugin | Letters as icons, icons of Steam itself, animation |
| Python | `decky` paths, logger, events, settings; `_main`, `_unload`, `_uninstall` and the other hooks; moving old settings; administrator rights, while their switch is on; `click` and `watchdog`; `injector`, which asks the person about Steam's windows first; the command `7z` for unpacking a whole archive, when the plugin's code or scripts name it | Other commands of a Steam Deck that this headset lacks |

A plugin that uses something missing says which feature it needed.

- **Your own pages** (`routerHook.addRoute`). Pressed in the plugin's panel, a page opens there, over the panel. Pressed on a page or in a menu of Steam's, it opens as a page of Steam's, with its address and values (`useParams`), and Steam's way back and forward works. When nobody pressed anything, it opens in the panel if that is open and visible, or else in Steam. It is drawn in a frame of its own, so your styles hold there and do not reach Steam's. It has the height of Steam's page, so a part with `height: 100%` can scroll inside. If the page breaks, Framey says so and offers a way back. An address that Steam has itself stays Steam's: choose one that begins with your plugin's name.
- **Dialogs and menus** (`showModal`, `showContextMenu`) open where the person is: in the plugin's panel, on its own page, or over Steam's page when its button stands there. Then Steam's page stays in sight behind them, and a menu opens at the button that you name. When Steam has no window to show them in, nothing opens, you get a dialog that counts as closed, and the person is told to open the plugin in Framey.
- **Long jobs.** A download or scan goes on when the page is closed, and Framey does not rest the plugin meanwhile. If the plugin is turned off or removed, its jobs end.
- **A plugin's own files** come from Framey itself, piece by piece, so a film is never held in memory whole, and the plugin's Python part does not start for them. A film or sound that was paused for long goes on where it was, whether that part rests or not. An address, also one from `getExternalResourceURL`, is right until the plugin is turned off or Framey starts anew, so ask for it when the page opens and do not save it. Eight files of a plugin are read at the same time, and more wait for their turn.
- **Between uses.** The Python part starts when you first open the plugin, then keeps running. When Framey needs [room for another plugin](plugins.md#worker-limits), it may stop one and start it again later. Plugins with jobs of their own, such as a timer, a thread or a `_main` that never ends, are stopped last.
- **A plugin's own code in Steam's windows.** Some plugins, such as those for themes, run code of their own in Steam's windows. Framey asks you about that separately, when the plugin first needs it, and its card has a button to take the yes back. Framey cannot see or undo what such code does, and it can reach your login. What it changed stays until the headset restarts.
- **Older files of a plugin.** When a plugin asks for its files from an older place to be moved, Framey moves them, and the plugin starts with its old settings. Its page says so once. First everything is copied to `older-files` in the plugin's data folder, `~/.local/share/framey/ID/`. You may delete that folder; Framey never does, until you remove the plugin with its settings.
  - Where both places have a file of the same name, the newer one stays and the other is in `older-files`. A default that the plugin made during this same start, or an empty file, does not count as newer.
  - There is no copy of more than 200 MB or 1,000 files, or when the drive is nearly full. They are moved all the same, and the plugin's log says that there is no copy.
  - A folder that others use too, such as `~/.config` itself, or that is Steam's or Framey's, stays where it is. So does one that the plugin wants moved to a place outside its own folders. The log says why, the call answers `""`, and the plugin starts.
- **`helpers`.** `download_remote_binary_to_path` uses Framey's own downloads: it answers `True` only when the SHA-256 is right, and otherwise the log says why. A plugin with administrator rights gets the file in the same way, fetched by its own helper. `is_systemd_unit_active`, `start_systemd_unit` and `stop_systemd_unit` work while the switch [Administrator rights](#administrator-rights) is on, and answer `False` without it. `get_homebrew_path` gives the plugin's own `DECKY_HOME`. What belongs to Decky's own server, such as `get_csrf_token`, is not there. `callServerMethod` of the older `serverAPI` answers `{success: false}` and says what to use instead.
- **Places in Steam.** `Navigation`, the older `Router` and `steam://` links open a game, its achievements, settings and controller layout, the library with its tabs and collections, downloads, screenshots, the store, Steam's settings by page, friends, the quick access card and Steam's menus. This works within 5 seconds after a press on the plugin, with the pointer or the controller's OK button, and one press opens one place. So no plugin takes you out of a game by itself. A link that would do something, such as start or remove a game, opens nothing, and the plugin and you are told so. `NavigateToChat` opens your friends as a page of the Steam community, because Steam has no chat window on the headset.
- **What a plugin reads of Steam.** A plugin that runs in Steam's pages can read what Steam's own page knows: games, their details, collections, downloads, achievements, settings. It can change none of it; such a call is refused in words. News of downloads comes in Steam's own form, at most four times a second.
- **Who uses the headset stays private.** Friends, mail addresses, pictures and the account's balance are not there. For the number and the name of the account, its page gets `76561202255233023` and `player`, the same on every headset: many plugins keep their settings by the number, and would stop without one. So two people who share a headset also share such settings, and a page that looks up your own profile by that number finds nothing. A plugin's Python part gets your real number in its place only where it needs it: when its code names Steam's `userdata` folder, where your saved games and shortcuts lie (it could read the number there itself), and in MoonDeck and Activity, which ask your own computer or account with it.
- **What you put into Steam's page yourself goes with your plugin.** A style, a box or another element is taken out when your plugin is turned off, updated or ended, also without an `onDismount`, if your code put it into the head, the body or the root of one of Steam's windows with `append`, `prepend`, `appendChild`, `insertBefore` or `insertAdjacentElement`. One that you made with `document.createElement`, where `document` is your plugin's own, is found anywhere. Your listeners on such a window, its document, root and body end too. A value that you set or removed on the root or the body with `style.setProperty` or `style.removeProperty` goes back to what it was before you, if nobody has changed it since. Everything else stays until Steam restarts, because nobody can tell whose it is: an element made with Steam's document and put deeper into Steam's drawing, what you wrote as text (`innerHTML`, `insertAdjacentHTML`), a class, a handler such as `onclick` or anything else that you changed on an element or a window of Steam's, and an element that holds something of Steam's or of another plugin's by then. Take those away in `onDismount`.
- **Objects on Steam's window.** A plugin that runs in Steam's pages and puts an object of its own on Steam's window keeps its hidden frame in memory until Steam restarts, also after it is turned off: about half a megabyte, plus whatever the plugin itself holds. Putting it there again under the same name does not add to that, but one more object each time does. So take away in `onDismount` what you put there.
- **One built-in fix.** Storage Cleaner's delete function has a known fault. Framey replaces it, only in the exact version it recognises. The original file is not changed.
- **Original files** stay under `vendor/decky` in the plugin's folder, with their licences. `decky-provenance.json` records where they came from and the checksum of each file.

## Add a plugin from a ZIP or a link

A plugin does not have to be in the Decky Store. In the Store, press **File or link** and choose the ZIP that its maker offers, or give the link of its project page or release on GitHub. [Using Framey](using.md#a-plugin-from-a-file-or-a-link) describes it step by step.

For makers: the ZIP needs `plugin.json` and the built `dist/index.js`, as for Decky Loader. When a release has several ZIPs, Framey takes the one with the project's name, with or without a version. Framey gives [administrator rights](#administrator-rights) only to the newest package that Decky's ordinary list has. Any other one goes in without them, and the page says so.

## Convert a ZIP yourself

This is for looking at a package on a computer. On the headset, the way above needs no command.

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
| `toaster` | In Framey's window one of Framey's messages, with its logo and buttons, and the same in Steam's list without a second pop-up. While the window is closed, Steam shows it. In your own plugin: `api.notify` and [`api.steam.notify`](plugins.md#messages-in-steam) |
| `SteamClient.System.RegisterForOnSuspendRequest`, `RegisterForOnResumeFromSuspend` | [`api.headset.onSleep`, `onWake`](plugins.md#sleep-power-and-network), or `headset_sleeps` and `headset_wakes` in `backend.py` |
| `SteamClient.GameSessions.RegisterForAppLifetimeNotifications`, `SteamClient.Downloads` | [`api.steam.games`, `api.steam.downloads`](plugins.md#downloads-and-running-games) |
| `Navigation`, `Router` and `steam://` links | [`api.steam.open`](plugins.md#places-in-steam), after a press |
| `openFilePicker` | [`api.files.choose`](plugins.md#files-and-folders-anywhere) |
| `useQuickAccessVisible` | `api.visible`, `api.onVisible` |
| `plugin.json` flags, `package.json` | Framey's [`plugin.json`](plugins.md#pluginjson) |

When `_main` fails, the error is in the plugin's log and its other functions go on. `_main` runs again the next time the plugin starts.

Two differences to plan for: a backend starts on its first call and stops after two quiet minutes, unless you set [`start_with_framey`](plugins.md#work-from-the-start-of-the-headset), and it has administrator rights only if Framey offers a [switch](plugins.md#administrator-rights) for them.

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
