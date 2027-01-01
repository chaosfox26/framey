# API map

Everything you can call from outside a Framey module. To write a plugin, start with the [quickstart](docs/developer-quickstart.md); [docs/plugins.md](docs/plugins.md) explains each call. For what is inside Framey, read [CODE_MAP.md](CODE_MAP.md).

`python3 tools/maps.py` checks the three tables between `maps:` markers against the code and names every row that is missing or gone. `--write` adds and drops rows. What each call does is written by hand and kept.

A `?` marks something you may leave out.

## What you can rely on

| Part | Promise |
|---|---|
| `Framey`, `api` and `framey_api` | **Stable** for API generation 1. A plugin that works today keeps working. |
| `plugin.json` fields | **Stable** for API generation 1. New: `backend.start_with_framey`, true or false: the backend starts with Framey and does not stop for being unused. |
| `api.compat`, `fy.compat` | **Experimental.** Used by converted Decky plugins. Do not build on them. |
| Requests between the page and the service | **Internal.** May change in any version. |
| Command-line tools | Their options and exit codes are kept; the wording of their output is not. |

## The smallest plugin

`plugin.json`

```json
{"id": "lamp", "name": "Lamp", "version": "1.0.0", "short": "Lamp", "api": 1}
```

`main.js`

```js
const api = Framey.register({
  render(box, api) {
    box.append(Framey.el("font-size:24px", "Hello"));
    api.call("get").then(r => box.append(Framey.el("", r.error || String(r.level))));
  },
});
```

`backend.py`

```python
def call(method, arg):
    return {"level": 50} if method == "get" else {"error": "unknown method"}
```

## In the page: `api`

`Framey.register({render, dispose, name, short})` returns `api`. The object also has `Framey.el`, `Framey.button`, `Framey.toast`, `Framey.fail` and `Framey.panelOpen`.

`api.call` never rejects: it gives back `{error}`. `api.target` gives you an object at once; its `css`, `js` and `remove` give back `{error}` in the same way. `api.fetch`, `api.resource`, `api.openURL`, `api.steam.read`, `api.steam.open` and `api.steam.notify` reject with an error that has a `code`.

<!-- maps:page -->
| `api.` | What it does |
|---|---|
| `id` | Your plugin's id. |
| `runtime.framey` | Framey's version. |
| `runtime.api` | The API generation, 1 today. |
| `runtime.platform` | The kind of headset, such as `linux-aarch64`. |
| `runtime.lang` | The person's language. |
| `runtime.plugin` | Your plugin's id. |
| `runtime.version` | Your plugin's version. |
| `visible` | True while Framey is open and on the screen. |
| `shown` | True while one of your own pages is on the screen. |
| `lang` | The person's language, such as `en`. |
| `events.on(name, fn)` | Runs your function each time your backend sends this event. Returns a function that stops it. |
| `events.once(name, fn)` | The same, for the next event only. |
| `events.off(name, fn)` | Stops a function you gave to `events.on`. |
| `i18n.add(lang, dict)` | Adds words for one language. |
| `i18n.load(lang)` | Loads the words in `locales/<lang>.json`. |
| `steam.downloads` | Steam's downloads: `now()` for the list, `on(what, fn)` for `change`, `begun`, `done` or `failed`. Only reads. |
| `steam.games` | The games that run: `now()` for the list, `on(what, fn)` for `change`, `started` or `ended`. |
| `steam.read(operation, args?)` | Asks one of three fixed questions about Steam's games. Changes nothing. |
| `steam.open(place, options)` | Opens a named place in Steam: a game, its store page, the library, downloads or settings. Only right after a press. |
| `steam.notify(message)` | Shows a message through Steam, also while Framey is closed. Your plugin's name is on it. |
| `headset.onSleep(fn)` | Runs your function before the headset sleeps. It has 0.8 seconds. |
| `headset.onWake(fn)` | Runs your function when the headset wakes, with the seconds it slept. |
| `headset.onPower(fn)` | Runs your function when the headset comes on or off the charger, or the charge changes. |
| `headset.onNetwork(fn)` | Runs your function when the internet can be reached, or no longer. |
| `headset.state()` | How it is now: `{sleep, plugged, charge, online}`. What is not known is `null`. |
| `compat.modules` | For converted Decky plugins only. |
| `timeout(fn, ms)` | Runs a function once, later. Cancelled when your plugin stops. |
| `interval(fn, ms)` | Runs a function again and again. Cancelled when your plugin stops. |
| `clear(handle)` | Cancels a `timeout`, `interval` or `raf`. |
| `on(target, type, fn, options?)` | Listens to a button or another page event. Removed when your plugin stops. |
| `cleanup(fn)` | Runs your function when your plugin stops. |
| `call(method, arg?, timeoutMs?)` | Asks your backend, and gives back its answer or `{error}`. |
| `run(name, ...args)` | Runs a function of your `backend.py`, for as long as it takes, with progress and a stop. |
| `jobs()` | What still runs, also from an earlier page, and what ended while no page listened. |
| `raf(fn)` | Runs a function before the next picture is drawn. For animation. |
| `notify(options)` | Shows a message, with up to three buttons. |
| `onVisible(fn)` | Tells you when Framey is opened or closed. |
| `onShown(fn)` | Tells you when your own page goes on or off the screen. Stop refreshing while it is off. |
| `t(key, vars?)` | Gives the words for a key in the person's language. |
| `openURL(url)` | Opens an `https` page in Steam's window, or in a browser that the person has installed. |
| `fetch(url, options?)` | Downloads from a public `https` address, or from a device at home that the person allowed (`home://`). |
| `stream(url, options?)` | Gives an answer from the internet as the browser's own `Response`, up to 128 MB. |
| `download(url, options)` | Saves a file of any size in your plugin's data folder, says how far it is, and goes on after a break. |
| `home.choose(key)` | Asks the person which device at home your plugin may use. Gives its name, or `null` for "Not now". |
| `home.state(key)` | Says how the last request to that device ended, or that it is not allowed or far away. |
| `resource(root, path, ttl?)` | Gives a link to one of your files, for a picture, sound or video. |
| `revoke(url)` | Ends such a link early. |
| `log(level, msg)` | Writes a line to your plugin's log. |
| `ui.button(options)` | A button. |
| `ui.toggle(options)` | An on and off switch. |
| `ui.slider(options)` | A slider. |
| `ui.list(options)` | A list to choose from. |
| `ui.group(...children)` | Puts controls beside each other. |
| `ui.dropdown(options)` | One line that opens a list to choose from. |
| `ui.tabs(options)` | Puts parts of a page behind tabs. |
| `ui.sections(options)` | A list of names on the left, and the open one's content beside it. |
| `ui.text(options?)` | A field to type in. |
| `ui.ask(question)` | Asks a yes or no question on top of your page. |
| `ui.menu(options)` | Opens a short list of things to do at the button or row that was pressed. |
| `ui.check(options)` | A check box. |
| `ui.order(options)` | A list the person can put in another order. |
| `ui.color(options?)` | A colour to pick or to mix. |
| `ui.value(options?)` | A label with a value beside it. |
| `ui.progress(options?)` | Shows how far something is, or that it is working. |
| `ui.spinner(options?)` | Shows that something is going on. |
| `ui.row(options)` | A line of your page, with something at its end. It can be one that is pressed. |
| `ui.part(options)` | A part of your page with a title. A fault in it stays in it. |
| `ui.picture(options)` | A picture that says when it is loading and when it did not come. |
| `ui.pictures(options)` | A row of pictures to go through and pick from. |
| `ui.scroll(options)` | An area of its own for much to read. |
| `ui.ticker(options)` | A name in one line that moves when it is too long and somebody points at it. |
| `ui.hints(options)` | Says what the buttons do, and listens for them. |
| `ui.screen(options)` | A screen of your own on top of the page. Gives what it was closed with, or null. |
| `ui.focus(element)` | Moves the focus to a control. |
| `pages.register(options)` | Adds an extra page, in the window or full screen. |
| `pages.open(id)` | Opens one of your extra pages. |
| `pages.close()` | Closes the page that is open. |
| `pages.list()` | Lists your extra pages. |
| `global.mount(id, options)` | Shows something outside the window: in a corner, on top of everything, or as a bar. |
| `target(name)` | Adds your styles or scripts to Steam's own page or its bottom bar. |
| `pickFile(options?)` | Lets the person choose a file. |
| `pickFolder(options?)` | Lets the person choose a folder. |
| `files` | Files and folders anywhere, once the person picked them: `choose`, `kept`, `list`, `read`, `write`. Missing if the chooser failed to load. |
<!-- /maps -->

`steam.read` takes `"visibleApps"`, `"app"` or `"focus"`. `steam.open` takes `"game"` or `"store"` with `{appId}`, or `"library"`, `"downloads"` or `"settings"`. `pickFile` and `pickFolder` are missing if the chooser failed to load.

Full types: [types/framey.d.ts](types/framey.d.ts).

## In the backend: `import framey_api as fy`

Your `backend.py` provides `call(method, arg)` and, if you want them, `startup(ctx)`, `migrate(ctx)`, `unload(reason)` and `uninstall(ctx)`. A failed call raises `fy.FrameyApiError`, which has a `.code` and a `.message`. Write `await` where the table does. After a `*`, name what you give: `timeout=10`.

<!-- maps:backend -->
| `fy.` | What it does |
|---|---|
| `PLUGIN` | Your plugin's id. |
| `API` | The API generation, 1 today. |
| `runtime.framey` | Framey's version. |
| `runtime.api` | The API generation, 1 today. |
| `runtime.platform` | The kind of headset, such as `linux-aarch64`. |
| `runtime.python` | The Python version. |
| `runtime.plugin` | Your plugin's id. |
| `runtime.version` | Your plugin's version. |
| `runtime.plugin_dir` | The folder your plugin is installed in. Do not save there: an update replaces it. |
| `dirs.config` | Your settings folder. |
| `dirs.data` | Your folder for files to keep. |
| `dirs.runtime` | Your folder for short-lived files. Gone after a restart of the headset. |
| `dirs.logs` | Your log folder. |
| `settings.get(key, default?)` | Reads one saved setting. |
| `settings.set(key, value)` | Saves one setting. |
| `settings.update(mapping)` | Saves several settings at once. |
| `settings.delete(key)` | Removes one setting. |
| `settings.all()` | Gives all your settings. |
| `settings.reset()` | Removes all your settings. |
| `log.dropped` | How many log lines were left out because there were too many. |
| `log.debug(msg, *args)` | Writes a detail to your log. |
| `log.info(msg, *args)` | Writes a line to your log. |
| `log.warning(msg, *args)` | Writes a warning to your log. |
| `log.error(msg, *args)` | Writes an error to your log. |
| `log.close()` | Closes the log. Framey does this for you. |
| `events.emit(name, payload?)` | Sends an event to your page. Gives `False` when it was not sent, and your log then says why. |
| `migrate.move(src, dst, overwrite?)` | Moves a file or folder to its new place. Safe to run twice. |
| `migrate.keys(mapping)` | Gives saved settings new names. Safe to run twice. |
| `migrate.copy_once(src, dst, marker)` | Copies something only the first time. |
| `migrate.snapshot()` | Keeps a copy of your settings before you change them. |
| `compat.backend(*, original_root, profile?, rpc_result_version?)` | For converted Decky plugins only. |
| `progress(part?, text?)` | Says how far a function is that the page runs with `api.run`. |
| `await fetch(url, *, method?, headers?, body?, timeout?, max_bytes?, dest?)` | Downloads from a public `https` address, also straight into a file. |
| `await download(url, to, *, method?, headers?, body?, sha256?, on_progress?)` | Saves a file of any size in your plugin's data folder, and goes on after a break. |
| `await resource_url(root, path, ttl?)` | Gives a link to one of your files, for your page to show. |
| `await resource_revoke(url)` | Ends such a link early. |
| `await list_dir(root, path?, *, hidden?, dirs_only?, exts?)` | Lists a folder that you may read. |
| `await headset_state()` | How the headset is now: charger, charge and network. What is not known is `None`. |
| `await picked()` | What the person picked for your plugin, with real paths. |
| `await steam_notify(title, body?, *, picture?, press?, sound?, popup?, duration?)` | Shows a message through Steam, also while Framey is closed. |
| `companion(name)` | Where the helper program that your plugin asked for is installed. |
<!-- /maps -->

Full types: [types/framey_api.pyi](types/framey_api.pyi).

## Command line

| Command | Does | Exit codes |
|---|---|---|
| `python3 tools/framey_plugin.py validate FOLDER` | Checks a plugin without running it | 0 good, 1 not valid, 2 wrong use, 3 file problem |
| `python3 tools/framey_plugin.py pack FOLDER --output FILE.zip` | Builds a release ZIP | the same |
| `python3 tools/framey_decky.py inspect FILE.zip --sha256 HASH` | Reads a Decky package without running it | 0 good, otherwise not |
| `python3 tools/framey_decky.py import FILE.zip --sha256 HASH --id ID --output FOLDER` | Converts a Decky package | 0 good, otherwise not |
| `python3 tools/pack_core.py --write-manifest` | Refreshes `core-files.txt` | 0 good |
| `python3 tools/pack_decky_runtime.py --output FOLDER --tag TAG` | Builds the Decky support download | 0 good, otherwise not |
| `python3 tools/check_steam.py` | Checks that what Framey needs is still in Steam's files. Only reads | 0 all there, otherwise not |
| `python3 tools/maps.py [--write]` | Checks or refreshes the two maps | 0 up to date, 1 not |

The service itself is started by `framey.service`. See [docs/using.md](docs/using.md#install-by-hand).

## Between the page and the service (internal)

A page asks, and one file answers. A secret token in the request says who asks, and the last column says who is heard:

- **Framey:** only Framey's own window.
- **plugins:** only a plugin that is on, and only for itself. Framey's own token is refused here.
- **anyone:** every script in that page, even without a token. Check what it sends with extra care.

`python3 tools/maps.py` asks the rule in `fy_access.py` for each call, so this column follows the code. The repair card has a token of its own, which is good for only its buttons: `loader_update`, `loader_roll`, `loader_first`, which is `loader_roll` to 1.0.1, and `start_plain`, only to turn plugins off and only while Framey runs.

<!-- maps:methods -->
| Request | What it does | Answered by | Who may ask |
|---|---|---|---|
| `loader_done` | Keeps this version of Framey: deletes the older copy. | `framey` | Framey |
| `loader_roll` | Goes back to the Framey you had before, or to 1.0.1 when asked for `first`. | `framey` | Framey |
| `loader_update` | Updates or repairs Framey itself. | `framey` | Framey |
| `admin_off` | Turns a plugin's administrator rights off, and stops its part at once. Its settings stay. | `fy_admin_window` | Framey |
| `admin_on` | Turns a plugin's administrator rights on. Without the App's part the switch stays on and waits. | `fy_admin_window` | Framey |
| `admin_state` | What the switch of one plugin shows; `refused` is why it cannot have the rights at all, then there is no switch. | `fy_admin_window` | Framey |
| `open_url` | Opens a web page in Steam, else in an installed browser. | `fy_browser` | plugins |
| `add` | Installs a plugin from the headset's own `store` folder. | `fy_calls` | Framey |
| `asset` | Does nothing now. Kept for older pages. | `fy_calls` | Framey |
| `disable` | Turns a plugin off. | `fy_calls` | Framey |
| `enable` | Turns a plugin on. A Decky plugin may have a question first (`ask`); the yes comes back as `{id, yes}`. | `fy_calls` | Framey |
| `fail` | Notes that a plugin's page failed. | `fy_calls` | Framey |
| `install` | Installs a plugin from a link. | `fy_calls` | Framey |
| `list` | Every installed plugin, and how it is doing. One that you renamed has your name and its maker's. | `fy_calls` | Framey |
| `loader` | Which Framey is running, and whether an older copy is kept. | `fy_calls` | Framey |
| `locale` | A plugin's words in one language. | `fy_calls` | plugins |
| `log` | Writes a line to a plugin's log. | `fy_calls` | plugins |
| `note_read` | Says that a person has read a note, so that it is not said again. | `fy_calls` | Framey |
| `panel` | Tells the service that the window opened or closed. | `fy_calls` | Framey |
| `reload` | Restarts all plugins. | `fy_calls` | Framey |
| `reload_one` | Restarts one plugin. | `fy_calls` | Framey |
| `settings_repair` | Repairs a damaged settings file, and keeps the damaged one. | `fy_calls` | Framey |
| `status` | Whether the settings file could be read. | `fy_calls` | Framey |
| `store` | The plugins in the headset's own `store` folder. | `fy_calls` | Framey |
| `toggle` | A press on the Framey icon, or word that Steam's bar has no place for it. | `fy_calls` | anyone |
| `uninstall` | Removes a plugin. | `fy_calls` | Framey |
| `catalog_assess` | Looks inside a Decky package without running it, or gives the answer of the check that was already asked for. | `fy_catalog` | Framey |
| `catalog_cancel` | Stops a running install, while that is still safe, or a running check. | `fy_catalog` | Framey |
| `catalog_details` | Everything about one plugin in the Store. With `"archived": true` only whether its maker closed the project, the one thing that GitHub may be asked for here. | `fy_catalog` | Framey |
| `catalog_import` | Turns a Decky plugin into a Framey one and installs it. | `fy_catalog` | Framey |
| `catalog_install` | Installs or updates a plugin from the Store. | `fy_catalog` | Framey |
| `catalog_job` | How far the install or the check is, or how the last one ended. | `fy_catalog` | Framey |
| `catalog_list` | One page of the Store's list. | `fy_catalog` | Framey |
| `catalog_sources` | Which Store list is used, and changing it. | `fy_catalog` | Framey |
| `choose_leave` | The person left without picking, or the question could not be shown | `fy_choose` | Framey |
| `choose_look` | What is in a folder, and the places that are one press away, while a plugin asks | `fy_choose` | Framey |
| `choose_take` | The person pressed: this file or folder is the plugin's from now on | `fy_choose` | Framey |
| `files_choose` | Asks the person for a file or folder anywhere, and waits for the pick | `fy_choose` | plugins |
| `decky_code_issue` | A short permit to load a converted plugin's script files. | `fy_decky_runtime` | plugins |
| `decky_code_revoke` | Ends such a permit. | `fy_decky_runtime` | plugins |
| `decky_code_touch` | Keeps such a permit alive. | `fy_decky_runtime` | plugins |
| `decky_room` | For a converted plugin that runs inside Steam: draw its panel at the marked place in Framey's window, or say why there is none. | `fy_decky_runtime` | plugins |
| `decky_runtime_enable` | Turns Decky support on or off, and downloads it the first time. | `fy_decky_runtime` | Framey |
| `decky_runtime_frontend` | The page half of Decky support. | `fy_decky_runtime` | Framey, plugins |
| `decky_runtime_remove` | Removes the Decky support download. | `fy_decky_runtime` | Framey |
| `decky_runtime_status` | Whether Decky support is on, which version, and whether plugins that were kept wait for it. | `fy_decky_runtime` | Framey |
| `decky_runtime_update` | Checks for newer Decky support, installs it, or goes back. | `fy_decky_runtime` | Framey |
| `decky_scripts` | A Decky plugin asked to run its own code in Steam's windows: the question about it, or the person's answer. | `fy_decky_runtime` | Framey |
| `dev_set` | Turns reloading by itself on or off for one plugin. | `fy_dev` | Framey |
| `dev_status` | Whether developer mode is on, and what it watches. | `fy_dev` | Framey |
| `devtools_info` | The list of Steam's pages. | `fy_dev` | Framey |
| `diag` | A snapshot of how Framey is doing. Developer mode only. | `fy_diag` | Framey |
| `download_answer` | The person's answer about a really large file. | `fy_download` | Framey |
| `download_stop` | Stop a plugin's download, from the line on its page. | `fy_download` | Framey |
| `mod_background` | Whether a plugin that starts with the headset may do so: `{id, on}`. | `fy_early` | Framey |
| `file_install` | Installs the ZIP that file_look showed, from `{place, path, identity, confirm}`, or with `link` instead of the place and path. Refuses a file whose content changed since. Keeps the version before, and puts it back when the new one does not start. Loads the window again. | `fy_file_install` | Framey |
| `file_look` | What is inside one chosen ZIP: name, version, maker (only its own claim), what it brings, whether it fits, `replaces` when it is another plugin with the id of an installed one, and `identity` for file_install. A Decky package answers `format: "decky"`. Changes nothing. | `fy_file_install` | Framey |
| `file_places` | The folders and ZIP names in Downloads, on the Desktop or on a memory card, for Framey's own file picker. Plugins use files_list, which has none of these. | `fy_file_install` | Framey |
| `link_look` | The same as file_look for `{link}`: an https address of a ZIP, or a GitHub project page. Addresses inside a home network are refused. The copy is held for 15 minutes, so file_install does not fetch it again. | `fy_file_install` | Framey |
| `files_list` | Lists a folder for the file picker. | `fy_files` | plugins |
| `try_alive` | The page says that it still answers, while something is being tried. | `fy_guest` | Framey |
| `try_cards` | The cards in "Make your own", with their code. | `fy_guest` | Framey |
| `try_start` | Runs one card beside your plugins. | `fy_guest` | Framey |
| `try_stop` | Ends what is being tried. A card's data goes with it. | `fy_guest` | Framey |
| `headset_heard` | A page says that its functions for one piece of news are through. | `fy_headset` | plugins |
| `headset_listen` | What a page wants to hear of the headset from now on. | `fy_headset` | plugins |
| `headset_play` | Plays sleep and waking to the plugin in the test room. | `fy_headset` | Framey |
| `headset_state` | Charger, charge, network, and whether sleep can be heard. | `fy_headset` | plugins |
| `home_answer` | The person allowed what the newest question shows. Counts once | `fy_home_ask` | Framey |
| `home_ask` | Who asks for a device at home, what for, and what it has now | `fy_home_ask` | Framey |
| `home_forget` | Takes a device back from a plugin, at once | `fy_home_ask` | Framey |
| `home_list` | The devices at home that a plugin may use | `fy_home_ask` | Framey |
| `home_look` | Looks once at a chosen or typed device and prepares the question. Sends it nothing | `fy_home_ask` | Framey |
| `home_search` | Looks for 3 seconds which devices announce themselves in the home network. With `stop` it ends the search that runs | `fy_home_ask` | Framey |
| `home_state` | How the last request to the plugin's device ended, or that it is not allowed or far away. Asks the device nothing | `fy_home_ask` | plugins |
| `inside_look` | Whether Valve's own menus and `FrameyReact` are on in Steam's pages now; `tools` for React's own tools once they are offered. A page that does not answer is left out, with `error`. Only in developer mode. | `fy_inside` | Framey |
| `inside_set` | Turns them on or off, until Framey ends, developer mode is turned off or Steam's page loads again. Only in developer mode. | `fy_inside` | Framey |
| `inspect_look` | Whether Steam's pages are open to a computer in the home network, the address to type, the seconds left and how many pages are open there. Only in developer mode. | `fy_inspector` | Framey |
| `inspect_set` | Turns that on, for an hour, or off at once: `{on}`. Only in developer mode. | `fy_inspector` | Framey |
| `check` | Looks for updates of all plugins. | `fy_jobs` | Framey |
| `finish` | Keeps this version of a plugin: deletes the older copy. | `fy_jobs` | Framey |
| `retry` | Tries the signed step of a protected update again. | `fy_jobs` | Framey |
| `rollback` | Goes back to a plugin's older copy. | `fy_jobs` | Framey |
| `update` | Updates one plugin. | `fy_jobs` | Framey |
| `language_list` | The languages Framey can speak, who has read them, and which one is chosen. | `fy_language` | Framey |
| `language_set` | Chooses Framey's language and draws the window again. | `fy_language` | Framey |
| `log_list` | Names the logs that the Log page can show: Framey's own and one for each plugin. | `fy_logs` | Framey |
| `log_read` | Gives the end of one log, newest line first, without private things. | `fy_logs` | Framey |
| `maint_get` | What is known about whether a plugin's project is still active. | `fy_maint` | Framey |
| `maint_prefs` | Whether to look that up by itself, and how long a project may be quiet. | `fy_maint` | Framey |
| `maint_refresh` | Looks it up again now. | `fy_maint` | Framey |
| `resource` | A link to a plugin's file. | `fy_media` | plugins |
| `fetch` | A download for a plugin. | `fy_net` | plugins |
| `own_fresh` | Empties the settings of a plugin in the test room, and starts it. | `fy_own` | Framey |
| `own_guide` | Opens the page that says how a plugin gets into the Store, and gives its address. | `fy_own` | Framey |
| `own_line` | One line of a plugin in the test room, to show a mistake. | `fy_own` | Framey |
| `own_list` | The plugins in the test room. | `fy_own` | Framey |
| `own_log` | What a plugin in the test room wrote, and its mistakes. | `fy_own` | Framey |
| `own_make` | Makes a plugin from a card, in the test room. | `fy_own` | Framey |
| `own_ready` | Moves a plugin from the test room to the others. | `fy_own` | Framey |
| `own_remove` | Deletes a plugin from the test room. | `fy_own` | Framey |
| `own_start` | Runs a plugin in the test room. | `fy_own` | Framey |
| `own_watch` | Loads the plugin in the test room again when a file is saved, or stops that. | `fy_own` | Framey |
| `panel_launch` | Opens a page in Framey's own window. | `fy_panel` | Framey |
| `panel_mode` | Changes where the window is shown. | `fy_panel` | Framey |
| `panel_status` | Where the window is now, and what is wrong with Steam or SteamVR. | `fy_panel` | Framey |
| `files_drop` | Takes a picked file or folder back from a plugin, at once | `fy_picked` | Framey |
| `files_kept` | What a person picked for one plugin, with the places | `fy_picked` | Framey |
| `files_own` | What the person picked for this plugin, without the places | `fy_picked` | plugins |
| `files_read` | Reads a piece of a file that the person picked, or that lies in a picked folder | `fy_picked` | plugins |
| `files_write` | Writes a whole file there, if the question said that the plugin may change it | `fy_picked` | plugins |
| `decky_icon` | From the open page of a converted plugin: whether Framey still wants a picture of its icon, or the picture itself, a PNG of 152 by 152 points. | `fy_pictures` | plugins |
| `picture` | The picture of an installed or listed plugin, or why there is none. The page names the plugin, never an address. | `fy_pictures` | Framey |
| `mod_name` | Gives a plugin a name of the person's own, or its maker's name back with an empty one. Also brings the page for it. | `fy_plugin_names` | Framey |
| `remote_on` | Turns remote access on with SteamOS's own program, after a yes. | `fy_remote` | Framey |
| `remote_seen` | The person has read that remote access was turned on. | `fy_remote` | Framey |
| `remote_state` | Whether computers in the network can sign in to this headset, and whether something else turned that on. | `fy_remote` | Framey |
| `window_page` | The window says which page it shows, so that Framey can open there again. | `fy_reopen` | Framey |
| `report_draft` | Writes a draft of a problem report, or of a report how a plugin did. | `fy_report` | Framey |
| `report_link` | Makes the link that opens the report on GitHub. | `fy_report` | Framey |
| `report_open` | Opens that link. You still press send yourself. | `fy_report` | Framey |
| `mod_freeze` | Keeps a plugin at its version, or stops doing so. | `fy_state` | Framey |
| `mod_hide` | Hides a plugin's shortcut, or shows it. | `fy_state` | Framey |
| `mod_order` | Changes the order of the plugins, and pins one to the top or unpins it. | `fy_state` | Framey |
| `mod_quiet` | Turns a plugin's messages in Steam off or on. | `fy_state` | Framey |
| `mod_sort` | Sorts plugins by name or in your own order. | `fy_state` | Framey |
| `prefs_set` | Saves your choices. | `fy_state` | Framey |
| `state_get` | Your saved choices, which plugins are off, hidden or frozen, the names you gave them, and how each is called in a question about trust when that differs. | `fy_state` | Framey |
| `steam_read` | Asks one of three fixed questions about Steam's games. | `fy_steam` | plugins |
| `steam_notify` | Shows a plugin's message through Steam, within the limits. | `fy_steam_messages` | plugins |
| `steam_news` | Answers as soon as Steam's downloads or the running games are newer than `turn`: `{what, turn}`. | `fy_steam_news` | plugins |
| `steam_open` | Opens a named place in Steam after a press: `{place, appId, page, id, text}`, or `address` from a Decky plugin. `moved_on` when the person went elsewhere meanwhile. | `fy_steam_places` | plugins |
| `dev_mode` | Turns developer mode on or off. | `fy_switches` | Framey |
| `start_plain` | Starts Framey again, without plugins or with them. | `fy_switches` | Framey |
| `target_add` | Adds a plugin's styles or scripts to a Steam page. | `fy_targets` | plugins |
| `target_remove` | Takes them out again. | `fy_targets` | plugins |
| `build_look` | Finds one open pull request of Framey and its exact commit. Only in developer mode. | `fy_try_build` | Framey |
| `build_try` | Installs exactly that commit, after a yes, and keeps the version from before. Only in developer mode. | `fy_try_build` | Framey |
| `update_news` | What the last look found, without looking: `{n, loader, plugins, store, decky}`, and `batch`, how the last "Update" ended, until a window says `{heard: id}`. `store` names the plugins whose updates come from the Store, and `lists` those of them that another list than Framey's own updates, each with that list. `decky` gives, for each plugin from the Decky Store, the list it came from. | `fy_update_news` | Framey |
| `autocheck_status` | Whether the daily check is on, and when it last ran. | `fy_updates` | Framey |
| `badge` | How many updates are waiting, for the dot on the icon. | `fy_updates` | Framey |
| `batch_apply` | Updates several plugins, one after another. With `keep`, `update_news` can say later how it ended. | `fy_updates` | Framey |
| `batch_plan` | What Update all would do, before it does it. | `fy_updates` | Framey |
| `companion_fetch` | Downloads the helper program that a plugin needs. | `fy_updates` | Framey |
| `loader_check` | Looks for a newer Framey. | `fy_updates` | Framey |
| `notes` | The release notes of one version. | `fy_updates` | Framey |
| `repair` | Installs the same version of a plugin again. | `fy_updates` | Framey |
| `ver_install` | Installs a version you chose. | `fy_updates` | Framey |
| `ver_list` | Which versions of a plugin exist. | `fy_updates` | Framey |
| `versions_back` | Changes the installed version and the kept one, with one press and no connection. | `fy_versions` | Framey |
| `versions_list` | Which versions of a plugin there are where it came from, one page at a time. | `fy_versions` | Framey |
| `versions_take` | Puts one of these versions in place, also the same one again. | `fy_versions` | Framey |
| `work` | Begins a function of the plugin's Python, brings its news and asks it to end. | `fy_work` | plugins |
| `work_stop` | Stop a plugin's long work, from the line on its page. | `fy_work` | Framey |
<!-- /maps -->
