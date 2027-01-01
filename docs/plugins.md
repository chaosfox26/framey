# Plugin reference

Everything a plugin can use, for API generation 1. To make your first plugin, follow the [quickstart](developer-quickstart.md). For a one-page list of every call, see the [API map](../API_MAP.md).

[The folder](#the-folder) · [plugin.json](#pluginjson) · [Page](#page-mainjs) · [Backend](#backend-backendpy) · [Helper programs](#companions) · [Installing](#installing) · [Updates](#updates-and-versions) · [Upkeep](#maintenance-status) · [Life of a plugin](#lifecycle) · [Security](#security-model) · [Developer tools](#developer-tools) · [Check and pack](#check-and-pack-a-plugin) · [Not supported](#not-supported)

Words used here: the **page** is your `main.js`, which runs inside Steam's interface. The **backend** is your `backend.py`, which runs in its own process, called a worker. The **loader** is Framey's own service.

Plugins are trusted code. Framey keeps one broken plugin from taking the window down. It is not a security sandbox (see [Security model](#security-model)).

## The folder

```
plugins/<id>/
  plugin.json       about your plugin; must be a JSON object
  main.js           the page; without it the plugin has no page of its own
  steam.js          optional: a part inside Steam, see Inside Steam
  backend.py        optional Python; its process starts on the first call if you write "api": 1
  locales/<lang>.json   optional words for api.i18n.load
```

Installs and updates also write `.source` (where it came from), `.version` (the commit), `.identity.json` (how that version was obtained) and, for Store plugins, `.catalog.json`. Leave those alone.

- The folder name is the plugin's id: 1 to 32 characters from `a-z`, `0-9`, `-` and `_`. A folder with any other name is skipped without a message.
- These ids are reserved: `_core`, `core`, `modules`, `settings`, `store`, `discover`, `developer`, `dev` and `decky-store`. Only a [plugin made for Framey 1.0](#plugins-made-for-framey-10) may have one of them, and never `_core` or `core`.
- A link to a folder works, and is marked as linked. Framey never updates a linked folder.
- Plugins are listed in folder-name order until you move them.

## plugin.json

```json
{"id": "starter", "name": "Starter", "version": "1.0.0", "short": "Starter", "api": 1, "framey": {"min": "1.0.2"}, "platform": ["linux-aarch64", "linux-x86_64"], "backend": {"timeout": 15, "idle": 120, "keepalive": false, "concurrency": 1, "memory_mb": 64, "startup_timeout": 10}, "data_version": 1, "i18n": {"default": "en"}}
```

| Field | Meaning |
|---|---|
| `id` | In a folder install the folder name is the id and any `id` in the file is replaced by it. In a zip it must match `[a-z0-9_-]{1,32}`. |
| `name` | Title in lists. Default: the id. |
| `short` | Short label for narrow places. Default: the first word of `name`. |
| `version` | Shown on the plugin's card and compared by updates. Dotted numbers with an optional leading `v` are ordered (`1.2.0`, `v1.2.0`). |
| `icon` | Your plugin's own picture, for example `"assets/icon.png"`, see [Icon](#icon). |
| `source` | GitHub link used for updates: `https://github.com/<owner>/<repo>`, optionally ending in `.git` or followed by `/tree/<branch>`. A `.source` file in the folder is used first if it holds a GitHub link. |
| `api` | **Write `"api": 1` in every new plugin.** It says that the plugin follows this guide; without it Framey may treat the plugin as [made for Framey 1.0](#plugins-made-for-framey-10). It is the API generation the plugin needs, an integer. This Framey provides 1. A higher value is reported as incompatible. |
| `framey` | `{"min": "X.Y.Z", "max": "X.Y.Z"}`. Lowest and highest Framey version supported; `max` is inclusive. |
| `platform` | List of `linux-aarch64` and/or `linux-x86_64`. Absent means any. |
| `backend` | Backend limits, see [Worker limits](#worker-limits), and [Administrator rights](#administrator-rights). |
| `timeout` | Top-level alias of `backend.timeout`. If both are set, `backend` wins. |
| `data_version` | Integer from 0. Increase it when the stored data changes shape; the loader then runs `migrate` (see [Backend hooks](#backend-hooks)). |
| `i18n` | `{"default": "en"}`: the language your own strings are in, used as fallback. |
| `home` | Devices in the person's home network that your plugin wants to use, see [Devices at home](#devices-at-home). |
| `steam` | `"steam.js"`: a file of yours that works inside Steam's own page, see [Inside Steam](#inside-steam). |
| `companions` | Optional helper tools that can be downloaded from your repository, see [Companions](#companions). |
| `privileged` | `{"installed": "<absolute path>", "helper": "<absolute path under /etc/>"}` for a protected component, see [Updates](#updates-and-versions). Ordinary plugins do not use it. |

The loader checks only that `name`, `version` and `short` are strings when present, and that the file is a JSON object. Out-of-range backend values are clamped to the limits in the table below, not rejected. An unknown field is ignored.

### Icon

`"icon": "assets/icon.png"` shows your picture on the tiles in Framey and, for a plugin in Framey's Store, on its card there.

- A PNG, JPEG or WebP file inside your plugin's folder. A square of 256 x 256 looks sharp everywhere. The middle is shown when it is not square.
- At most 256 KB, and 1024 points wide and high. SVG is not taken, because an SVG can hold scripts. A JPEG may have at most 100 passes; an ordinary one has about ten or fewer.
- Without an icon, Framey draws a tile with the first letter of the name and a shape made from the `id`. So each plugin has a look of its own, and nothing has to be changed for it.
- An icon that cannot be used never stops your plugin. Framey shows its own tile and writes the reason in its log. [The checking tool](#check-and-pack-a-plugin) says it as well.

### Plugins made for Framey 1.0

Plugins made for Framey 1.0 keep working as they are. Their makers do not have to change anything.

Framey takes a plugin for one of these when its `plugin.json` has **none** of `api`, `framey`, `platform`, `backend`, `timeout`, `data_version`, `companions`, `i18n`, `privileged` and `decky_compat`. If you forget `"api": 1` in a new plugin, and name none of the others, this is what happens:

- `main.js` runs as a script of Framey's page, with the one `Framey` object that 1.0 had.
- **Any script in Framey's page can call your backend.** With `"api": 1`, only your own page can.
- The backend starts together with Framey and stays on, so it uses memory all the time. Its calls have no time limit, and 32 can run at once.
- A backend that needs more memory than is free goes on in swap, as in 1.0, and gets slower. If it needs more than about 500 MB, or little swap is free, it runs out. In a call, only that call fails, with its reason. If work that the backend does by itself runs out, Framey starts the backend again. Its card and the log say so.
- `startup`, `migrate`, `unload` and `uninstall` are called only if the function has a parameter named `ctx`, `context` or `reason`, or if `backend.py` mentions `framey_api`. In 1.0 these names had no meaning.
- After the plugin is turned off, tasks of its backend may go on for up to 5 seconds, to tidy up.

If you made a plugin for 1.0 and want to follow this guide now, add `"api": 1` and test it again. From then on the limits in this guide apply.

### Compatibility

`framey.min`, `framey.max`, `api` and `platform` are checked before anything is installed: for a zip, a local store entry, a URL install, and a new package during an update (checked after the archive is verified and before anything is swapped). A mismatch is refused with a message naming both sides, for example `Needs Framey 1.1.0 or newer; you have 1.0.2` or `Built for linux-x86_64; this headset is linux-aarch64`.

- A plugin that declares none of these is "Compatibility not declared" and nothing is blocked.
- A field of the wrong type, or a version that cannot be read, makes the plugin incompatible with the message `plugin.json compatibility fields are not valid`.
- An installed plugin that becomes incompatible (after a Framey update, for example) still loads and is only flagged.
- Platform aliases `linux-arm64` and `linux-amd64` are accepted and normalized to `linux-aarch64` and `linux-x86_64`, respectively. These aliases name the same architectures; they do not provide cross-architecture emulation.
- A short `framey.max` without a prerelease qualifier constrains a series: `"1"` permits the 1.x series and `"1.2"` permits the 1.2.x series. A full maximum such as `"1.2.3"`, or an explicit prerelease maximum such as `"1.2-rc.1"`, is a precise inclusive upper bound. Build metadata (`+build`) does not affect version ordering or turn a short maximum into a precise bound.

### What "works" means

`platform` and the version fields say what your plugin asks for. Framey compares them with the headset. It cannot tell whether the plugin does its job.

The Steam Frame is ARM64 (`linux-aarch64`). If you ship programs, libraries or Python extensions, each one needs an ARM64 build. Paths and devices from a Steam Deck may not exist here. Try the plugin on a headset before you say it works there, and keep controls at least 48 px high.

## Page: main.js

`main.js` is evaluated as the body of a function that receives your `Framey` object. Top-level `let`, `const` and `var` stay local to your file.

```js
const api = Framey.register({
  render(box, api) {
    box.append(Framey.el("font-size:28px;font-weight:700", "Hello"));
  },
  dispose() {
    // optional: your own cleanup (see Cleanup)
  },
});
```

- `Framey.register(object)` must be called once per file. A second call throws `this module is already registered`. It returns the `api` object.
- `render(box, api)` runs each time your page is opened, into an empty `box`. Put one-time setup (event subscriptions, pages) outside `render`.
- `name` and `short` in the object override `plugin.json`.
- `Framey._meta` is no longer on the global `Framey`. The object you receive still has a `_meta` copy of the manifest, but do not use it. Use `api.id`, `api.runtime.version` (manifest version) and `api.runtime.plugin`.
- `Framey.call(id, method, arg)` ignores its first argument and always calls your own backend. Use `api.call(method, arg)`.
- The global `window.Framey` is the loader's object, not your API. Do not add to it. Its `pages` and `plugins` registries are read-only to plugins: `plugins` is a frozen array of frozen plugin objects, and the global `dispose` needs the loader's core token, which plugins do not have. Your own `Framey.dispose()` stops only your plugin.

### Helpers on Framey

| Helper | Use |
|---|---|
| `Framey.el(css, text?)` | `div` with inline CSS and optional text. While `render` runs it is marked with your id and removed on cleanup. Nodes created later are not marked: set `node.dataset.fy = api.id` yourself (the starter does). |
| `Framey.button(text, css, onclick)` | Centered tappable button. Gated by trusted input (see below). |
| `Framey.toast(text, ms?)` | Short message over the page; 200 characters, 2500 ms by default, at most 60000 ms. |
| `Framey.fail(id, error)` | Shows `Module <id> failed: <message>` for 4 seconds. |
| `Framey.panelOpen` | Whether the panel is open. Prefer `api.visible`. |

### The api object

| Member | Use |
|---|---|
| `api.id` | Your plugin id. |
| `api.runtime` | Frozen `{framey, api, platform, lang, plugin, version}`. |
| `api.visible` | True while the panel is open and the document is visible; this does not indicate which plugin tab is selected. `api.onVisible(fn)` reports changes. |
| `api.shown` | True while one of your own plugin's pages is on the screen. `api.onShown(fn)` reports changes. |
| `api.lang` | Current language. |
| `api.t(key, vars?)`, `api.i18n` | Translations, see [Translations](#translations). |
| `api.call(method, arg, timeoutMs?)` | Backend call. Resolves to the backend result or `{error}`. Never rejects. |
| `api.fetch(url, opts?)` | HTTPS request through the loader. Rejects with an `Error` whose `code` is set. |
| `api.stream(url, opts?)` | The same for up to 128 MB (text and JSON 32 MB), as the browser's own `Response`. See [Large downloads](#large-downloads). |
| `api.download(url, {to})` | Saves a file of any size in your data folder. See [Large downloads](#large-downloads). |
| `api.openURL(url)` | Opens an `https` link, see [Links](#links). |
| `api.steam.read(what, args?)` | Read-only facts about Steam's games, see [Steam facts](#steam-facts). |
| `api.steam.downloads`, `api.steam.games` | Steam's downloads, and the games that run: how it is now, and a word when something begins, is done, fails or ends, see [Downloads and running games](#downloads-and-running-games). |
| `api.steam.open(place, options?)` | Opens a named place in Steam after a press, see [Places in Steam](#places-in-steam). |
| `api.steam.notify({title, body, picture?, press?, onPress?, …})` | A message shown by Steam, also while Framey is closed. A press on it opens your page, see [Messages in Steam](#messages-in-steam). |
| `api.headset` | The headset goes to sleep, wakes up, is charged, has a network, see [Sleep, power and network](#sleep-power-and-network). |
| `api.resource(root, path, ttl?)`, `api.revoke(url)` | URL for a file in your data or runtime folder. |
| `api.events.on/once/off` | Backend events. |
| `api.notify(opts)` | Notification with optional action buttons. |
| `api.timeout`, `api.interval`, `api.clear`, `api.raf` | Timers and frame callbacks that the loader cancels on cleanup. |
| `api.on(target, type, fn, opts?)` | Listener removed on cleanup. |
| `api.cleanup(fn)` | Extra teardown function, run on cleanup. |
| `api.onVisible(fn)` | Visibility callback, removed on cleanup. |
| `api.onShown(fn)` | Runs `fn(true)` when your page comes on the screen and `fn(false)` when it goes. Stop timers and refreshing while it is off. Removed on cleanup. |
| `api.ui` | Controls, see [Controls](#controls-and-trusted-input). |
| `api.pages` | Panel tabs and full-screen pages. |
| `api.global.mount(id, opts)` | Elements in the corner, overlay or top bar zones. |
| `api.target(name)` | Injected CSS or JavaScript, see [Injection targets](#injection-targets). |
| `api.pickFile(opts?)`, `api.pickFolder(opts?)` | File and folder chooser. |
| `api.files` | Files and folders anywhere, once the person picked them, see [Files and folders anywhere](#files-and-folders-anywhere). |
| `api.run(name, ...args)`, `api.jobs()` | Runs a function of your Python for as long as it takes, with progress and a stop, see [Long work](#long-work). |
| `api.log(level, msg)` | Writes to the loader log (`debug`, `info`, `warning`, `error`). At most 5 lines per second. |

Keep diagnostic messages short and specific. Do not log credentials, tokens, full URLs, personal identifiers or private paths; raw exception text and plugin payloads can contain these details. Use a fixed description of the failed operation unless you have explicitly sanitized the data. Logs are not automatically suitable for a public issue. Contain callback failures so other listeners and cleanup can continue, and use bounded diagnostics rather than repeated popups.

### Backend calls

`api.call(method, arg)` sends `call(method, arg)` to your backend and resolves with what it returns. The result must be JSON and at most 768 KiB. The promise resolves to `{error: "<message>"}` when the backend raised an exception, timed out, crashed, is busy, failed to start, or has no backend. The page waits up to 60 seconds for the reply (`Framey module did not reply in 60 s`). With `timeoutMs` it waits that long plus 10 seconds instead. This changes only how long the page waits; the worker's own limit (`backend.timeout`, 10 s by default) normally answers first. Typical messages: `backend call timed out after 15 s; module not responding`, `module busy; too many pending calls`, `module crashed; try again in 5 s`. After the plugin is disposed it resolves to `{error: "module disposed"}`.

Validate every argument in the backend. The page is untrusted input.

**Framey calls your backend too.** After an update or an install from the Store, it calls `call("__ping__", None)` once, to see that the backend starts. Your answer is ignored, and so is an error. If the backend cannot start or ends, the update or install is undone. So let `call` treat an unknown method as harmless, as the examples do: answer with an error, and never exit.

**When your backend raises an exception**, the page gets only its message, up to 300 characters. The full traceback is in `worker.err` in the [log folder](#lifecycle). Look there first.

### Long work

This is new after 1.0.1: check for `api.run` first if your plugin should also run there.

`api.run` runs **a function of your `backend.py` by its name**, with ordinary arguments, whether it takes a moment or an hour. You need no `call` for it:

```python
import framey_api as fy


def convert(name, quality=2):
    for done in range(100):
        ...
        fy.progress(done / 100, "Converting " + name)
    return {"file": name}
```

```js
const job = api.run("convert", "film.webm", 3);
job.progress(now => (bar.value = now.part || 0));
stopButton.onclick = () => job.stop();
try {
  const { file } = await job;
} catch (error) {
  if (error.code !== "stopped") words.textContent = error.message;
}
```

- **Which functions.** All that are written in `backend.py` itself, but not names that begin with `_`, not `call`, `startup`, `unload`, `migrate` and `uninstall`, and not what the file only imports. If you write `__all__ = ["convert"]`, exactly those. Check the arguments as in `call`.
- **`def` or `async def`.** A `def` runs in a thread of its own, so it may read, copy and compute without holding anything up. Several can run at the same moment, so take care of what they share. An `async def` runs in your plugin's loop.
- **How far it is.** `fy.progress(0.4)`, `fy.progress("Copying")` or both. The number is from 0 to 1. Call it as often as you like: at most four pieces of news a second go out, and the last one always arrives. The page gets `{state, part, text}`, with `part` `null` until you give a number. `state` is `waiting`, `running` or `stopping`.
- **The page may close.** The work goes on. When a page opens again, `await api.jobs()` gives all that still runs, and what ended while no page listened, up to 16 results or 1 MB. Each is the same as what `api.run` gives, with its `name` and `now`:

  ```js
  for (const job of await api.jobs()) if (job.name === "convert") follow(job);
  ```

  Mostly the window is loaded anew when it opens, and then your variables are gone, but `api.jobs()` still has the work and its result. Sometimes the page was only hidden: then your script went on, heard the end itself, and `api.jobs()` no longer has that one. So keep the job in a variable outside `render` too, and look at both when the page opens. The card **Work that takes long** does that.

- **The person sees it** on your plugin's page in Framey: "Converting film.webm, 40%", with Stop. So write sentences for people. In the list of plugins stands "Working".
- **The end.** `job.stop()` and the person's Stop ask it to end. In an `async def` that is asyncio's `CancelledError` at the next `await`; in a `def` the next `fy.progress()` raises `fy.Stopped`, which is the same kind. So use `finally` to tidy up, and do not catch it with `except BaseException`. If you return something after that, it counts as done. The same happens before `unload`, when your plugin is turned off or updated.
- A `def` that never calls `fy.progress` does not notice `job.stop()`, so call it now and then in long loops. If the person pressed Stop and nothing ends within 10 seconds, Framey ends your plugin's process, and the next call starts it again.
- **How many.** 32 at once for each plugin, and 96 more wait. They take no place from `api.call`. Each running `def` counts as about 0.6 MB of your memory.
- While something runs, your plugin does not rest and is not stopped for another one. Only after 10 minutes without any `fy.progress` may it have to rest when another plugin needs the room.
- It rejects with an `Error` that has a `code`: `stopped`, `exception` (your function raised; the message is its own, and the whole trace is in `worker.err`), the code of a `fy.FrameyApiError` that you raise, `no_function`, `bad_result` (not JSON), `too_large` (over 768 KiB), `busy`, and `exit` or `memory` when your plugin's process ended.
- It does not outlive a restart of Framey. If your work must go on then, note in `fy.settings` where it was, and go on in `startup`.

### Storage

The page has no storage API. Keep saved state in the backend (`framey_api.settings`) and read and write it with `api.call`. The page can keep a short-lived value in memory, but it is lost on reload.

### Events

The backend calls `framey_api.events.emit(name, payload)`. The page receives it with `api.events.on(name, (payload, info) => ...)`. `info` is `{name, dropped, open, tab}`; `dropped` counts events lost since the last delivery. `on` and `once` return a function that unsubscribes.

- Names match `[A-Za-z0-9_.-]{1,40}`, and `Status` and `status` are two different names. A name with a slash or a space never arrives. Payloads are JSON of at most 768 KiB, as large as an answer to a call.
- An event that is not sent says why in your plugin's log: a wrong name or wrong data once for each name. `emit` then returns `False`; it never raises. Listening for a name that can never arrive also puts a line there, once for each name.
- Up to 100 events and 1 MB a second are sent on. What comes faster waits and arrives in order: up to 500 events, or 2 MB. Only what comes beyond that is dropped and counted. A line in your plugin's log then says how many and names the first, about a second later and at most once a minute. What was dropped after that line is in the next one, or in one written when the plugin ends.
- While no page is open, nobody hears events, and none is kept for later. Let a page ask for the present state when it opens.
- A page holds at most 64 subscriptions.
- Only events from your own backend reach `api.events`. Loader events (update results, progress) are never delivered to plugins.

### Notifications

`api.notify({title, body, icon, duration, actions, onaction, onclose})` returns `{id, dismiss()}`.

- Above the title stands "From your plugin:" and its name from `plugin.json`, so the person sees who sent it. `title` up to 80 characters, `body` up to 400, `icon` up to 8; nothing is shown if both are empty. `duration` in milliseconds, default 4000, at most 60000.
- Up to 3 actions `{id, label}` (label up to 40 characters). An id of `open:modules` or `open:settings` opens that panel page. `onaction(id)` runs on a tap; `onclose(reason)` gets `timeout`, `dismiss`, `action` or `dropped`.
- At most two notifications per plugin on screen; the rest wait in a queue.

### Messages in Steam

`api.notify` shows a message inside Framey, so nobody sees it while Framey's window is closed. For a timer, a finished download or an alarm, let Steam show it:

```js
await api.steam.notify({ title: "Tea is ready", body: "Four minutes are over" });
```

```python
import framey_api as fy


async def timer_done():
    try:
        await fy.steam_notify("Tea is ready", "Four minutes are over")
    except fy.FrameyApiError as error:
        fy.log.info("Steam did not take the message: %s", error.code)
```

- The heading is your plugin's name from `plugin.json` (up to 40 characters) and Framey's own words, such as "Lamp (Framey plugin)", so nobody takes it for a message from Steam. `title` (up to 80 characters) and `body` (up to 200) follow as one line of plain text. Give at least one of them.
- **Nothing more is needed for the rest:** the message has your plugin's icon, and a press on it opens your page in Framey, also from Steam's list and long after it was shown.
- **It stays in Steam's list,** behind the bell, until about two days after somebody has looked. What comes while nobody wears the headset, during a game or while Steam is away is there afterwards. After a restart of Steam, Framey puts back what nobody had looked at, without a second pop-up. It keeps the last 5 of a plugin and 12 in all.
- `{requested: true}` means that Steam took the message, not that somebody saw it. People can turn Steam's messages off, always or during a game. So keep what matters, such as a timer that ended, on your plugin's page too.
- People can also turn them off for one plugin in Framey. You then get the code `turned_off`: carry on without the message.
- A plugin may send 3 in a minute and 20 in an hour, and all plugins together 6 in a minute. More is refused with `rate_limited` and not sent later. Wait for one before you send the next, or you get `busy`.
- Other codes are `invalid_arguments`, `messages_gone` (this version of Steam does not take them: the message is shown in Framey's window when that opens), `steam_unavailable` and `timeout` (it is put into Steam's list when Steam is back, so do not send it again), `bad_place`, `not_allowed` and `unavailable` (a part of Framey is missing or does not answer).
- **A timer that must go off belongs in the backend,** with `"keepalive": true` in `plugin.json`. Without it the backend stops 120 seconds after its last call, and your timer with it. If it has to go off also when nobody opened your page since the headset started, add [`"start_with_framey": true`](#work-from-the-start-of-the-headset).
- Send only what the person asked to be told. A message has no buttons.

If you want more than that, say so:

```js
await api.steam.notify({
  title: "Tea is ready",
  picture: "teapot.png",
  press: { page: "timers" },
  sound: false,
});
```

| Name | Meaning |
|---|---|
| `picture` | A PNG, JPEG or WebP file in your plugin's folder, up to 256 KB and 1024 points wide and high. Never a web address. If it is no good, the message comes with Steam's own small picture, and your log says why. |
| `press` | What a press does instead of opening your page: `{ page: "id" }` opens one that you registered with `api.pages`; `{ place: "game", appId: 620 }` a [place in Steam](#places-in-steam); `{ call: "stop", arg: 1 }` calls your backend; `false` does nothing. When the page, place or call fails, your page opens. |
| `onPress()` | Only on the page and in `steam.js`: your own function. It runs if the page that sent the message is still there, and otherwise `press` counts. It counts as a press on your plugin, so it may open one place, for example `api.steam.open("plugin")`. |
| `sound` | `false` for none. Otherwise it is Steam's usual one, and none if the person turned Steam's sounds off. A number from 1 to 63 is one of Steam's other sounds. |
| `popup` | `false` puts it only into the list. |
| `duration` | How long the pop-up stays, in milliseconds, from 1000 to 15000. It is 5000 if you say nothing. |

In Python they have the same names, without `onPress`: `await fy.steam_notify("Tea is ready", press={"call": "stop"})`.

### Sleep, power and network

Framey hears from SteamOS itself when the headset goes to sleep and wakes up. Steam's pages have no part in it, so an update of Steam does not take it away.

```js
api.headset.onSleep(() => api.call("save"));   // the headset waits for it, for a moment
api.headset.onWake((slept) => refresh());      // seconds, or null when that is not known
api.headset.onPower(({ plugged, charge }) => {}); // on or off the charger, or the charge changed
api.headset.onNetwork((online) => {});         // the internet can be reached, or no longer
const { sleep, plugged, charge, online } = await api.headset.state();
```

The same in `backend.py`, as functions that Framey calls when they are there:

```python
def headset_sleeps():
    fy.settings.set("paused", True)


async def headset_wakes(slept):
    await catch_up(slept)


def headset_power(now):  # {"plugged": True, "charge": 71}
    pass


def headset_network(online):
    pass
```

- **Before sleep there is little time.** All plugins are told at once, and the headset waits until they are done, but never longer than a second. 0.8 seconds of it are yours. Save or mute, and leave the rest for `headset_wakes`.
- **`onSleep` waits for a promise** that your function gives back. Without one it is done at once.
- **Each `on...` gives back a function that ends it.** All of them end with your plugin.
- **A page hears only while Framey's window is there.** What must always happen belongs in `backend.py`.
- **A backend hears only while it runs.** One that rests was told `unload("idle")` first, so save there too. `"keepalive": true` in `plugin.json` keeps it running, as far as there is room. `"start_on_wake": true` starts it when the headset wakes, if there is room, and then calls `headset_wakes`. The person can turn that off with **Works in the background** on the plugin's page. After a crash it is not started at waking again until somebody uses it or Framey starts anew.
- **What cannot be known is `null`**, and `sleep` is then `false`. So check before you promise anything on your page.
- **Try it without going to sleep.** In the test room press **Change it**, then **Play sleep**. Your plugin hears both within two seconds, and Framey says whether it was quick enough.
- When somebody sleeps is private. Framey writes it nowhere, and your plugin should have a reason if it does.

### Translations

Strings live in `locales/<lang>.json` as a flat object of string values (at most 64 KiB and 2000 keys; keys at most 128 characters, values at most 1024). Load them with `await api.i18n.load("de")`, or add them directly with `api.i18n.add(lang, dict)`.

The lookup order is the user's language, its base language (`de` for `de-AT`), the `i18n.default` from `plugin.json`, then `en`. A missing key returns the key itself.

- Placeholders: `api.t("hello", {name: "Frame"})` fills `{name}`.
- Plurals: pass `count`. The loader tries `key_zero` (only when count is 0), then `key_<plural category>`, then `key_other`, then `key`.

### Pages and mounts

`api.pages.register({id, title, mode, render(box, ctx), onclose})` returns `{open(), close(), remove()}` or `{error}`.

- `id` matches `[A-Za-z0-9_.-]{1,40}`. The ids `core`, `modules`, `settings`, `store`, `discover`, `developer`, and `dev` are reserved.
- `mode: "panel"` (default) adds a page inside the Framey window. `mode: "full"` shows a full-screen page with a Back button.
- `ctx` is `{id, plugin, mode, api, close()}`. At most 8 pages per plugin.
- `onclose()` runs when the person leaves the page, also when they only pick another tab. Stop the page's work there. The type file also names `leave`: Framey calls that itself, so do not use it.

`api.global.mount(id, {zone, render(el)})` returns `{el, unmount()}` or `{error}`. Zones are `corner` (bottom right), `overlay` (full screen; only your element takes pointer input) and `bar` (a strip across the top). At most 8 mounts per plugin.

### Pickers

`api.pickFile({title, root, path, exts})` and `api.pickFolder({title, root, path})` open a chooser and resolve to `{root, path}` (a file also has `name`), or `null` when cancelled. Only one chooser is open at a time.

The roots offered to a page are your plugin's data folder (named `data`) and the folders listed in `file_roots` in `~/.config/framey/loader.json`. The home folder, `/run/media` and the config folder are never offered from the page. The chooser works in three steps:

1. **Roots.** The first request has no `root`. The reply lists only the roots, as `{id, label}` entries; `entries` is empty. The chooser opens the root you passed in `root` if it is offered, otherwise the data folder.
2. **Browse.** A request with a named root lists that folder as before. The top-level listing of a root also carries `roots`, so the labels stay the same.
3. **Pick.** A folder resolves to `{root, path}`; a file resolves to `{root, path, name}`.

If no root is available the chooser says so. `exts` limits files to the listed extensions (up to 16). `file_roots` takes up to 8 absolute folders under `/home/`, `/run/media/` or `/mnt/`; the home folder itself cannot be a root, but folders inside it can.

### Files and folders anywhere

`api.files.choose` lets the person look through their own files and pick. **What they press is what your plugin may use from then on.** There is no second question, and choosing the same folder again gives the same entry.

```js
const got = await api.files.choose({ folder: true, write: true });
if (got) {
  const [music] = got; // { root: "picked-…", path: "", name: "Music" }
  const { entries } = await api.files.list(music.root, "", { exts: ["mp3"] });
  await api.files.write(music.root, "playlist.txt", entries.map(x => x.name).join("\n"));
}
```

| Option | Meaning |
|---|---|
| `folder` | `true` for a folder. Without it, a file |
| `several` | `true` for several files of one folder, up to 200 |
| `write` | `true` if you want to change it. The page says so while the person chooses |
| `types` | Only files whose names end so: `["png", "jpg"]`, up to 64. The person can show the others |
| `hidden` | `true` shows hidden files at once |
| `start` | The `root` of an earlier pick. Without it, the folder used last |

- It resolves to a list, or to `null` when the person left. It is refused with `not_shown` when your page is not on the screen, with `replaced` when you ask again meanwhile, and with `busy` while another plugin's question is on the screen.
- Ask when somebody presses your button. For one second after the person left, asking again gives `null` at once, so that nobody is kept on that page.
- The part of your plugin that runs inside Steam (`"steam"` in `plugin.json`) can ask too. Framey's window comes up with the question and goes away afterwards. That needs a press in Steam just before. Without one it happens only while no game is in front, and only once; then you get `not_shown` until the person has pressed or picked something.
- `api.files.kept()` gives what your plugin has: `[{root, name, write, here, files?}]`. `here: false` means not there now, for example a card that is out, or another card with the same name. The entry works again when it is back.
- `api.files.list(root, path, {hidden, dirs_only, exts, limit})` answers like `fy.list_dir`. `limit` is 500 if you do not say, and at most 10,000.
- `api.files.read(root, path, {from, max_bytes})` gives `{text}` or `{b64}` with `{bytes, size, truncated}`, up to 512 KiB at a time. Go on with `from` plus `bytes`. Pictures, sound and films go through [`api.resource`](#media) with the same `root`.
- `api.files.write(root, path, text)` or `(root, path, {b64})` writes the whole file: the old one or the new one, never half. Its folder must be there. One message holds 256 KiB.
- For a picked file, `path` is its name. Files beside it stay closed.
- Refusals have a `code`: `not_picked` (also after it was taken back), `not_there`, `only_read`, `system`, `private`, `denied` (also for a file that the person made read-only), `bad_path`, `not_file`, `not_dir`, `no_room`, `not_written` (the file is as it was), `bad_data`, and `too_large` for a message over 256 KiB. `not_saved` means that Framey could not keep the pick, so there is none.

You never learn where the folder lies. Your `backend.py` does, with `await fy.picked()`. What belongs to the system can be picked for reading only, and the whole home folder too. Keys, browser profiles, Steam's sign-in files and Framey's own files stay closed, also inside a picked folder. The person takes a pick back on your plugin's page, under More.

### Media

`api.resource("data" | "runtime" | root, "sub/file.png", ttl?)`, where `root` is one [the person picked](#files-and-folders-anywhere), resolves to a URL for `<img>`, `<audio>` or `<video>`. Only these types are served: png, jpg, jpeg, webp, gif, svg, mp3, ogg, wav, mp4, webm, json and txt. The path is relative and may not contain `..`.

- Page calls return files up to 1 MiB (1,048,576 bytes) inline as a `data:` URL. A backend's `fy.resource_url` returns the inline form only up to 589,440 bytes, because its reply is capped at 768 KiB (786,432 bytes) and base64 adds a third; larger files get a token URL.
- Larger files are served by the loader on `127.0.0.1` under a token. The token lasts `ttl` seconds (default 600, at most 3600); call `api.revoke(url)` to end it early. Asking again for the same file gives the same URL and restarts its time.
- **A plugin can have 4 such URLs at a time**, and all plugins together 16. A fifth ends the oldest, without a message, even while that file is playing. If you show more large files, ask for each URL when you need it, and revoke those you have finished with.

### Fetch

`api.fetch(url, {method, headers, body, timeout, max_bytes})` resolves to `{status, headers, text, b64, bytes, truncated, path}`.

- Only `https` links to public addresses. Loopback, private, link-local and CGNAT addresses are refused. Redirects are followed for up to 5 hops and must stay on `https`. Developer mode also allows `http`.
- `method` is GET, HEAD, POST, PUT, PATCH or DELETE. The request body is at most 256 KiB. `body` is text; to send a file or bytes from a page, give `body_b64` (base64) instead, up to about 180 KiB. `max_bytes` defaults to and is capped at 512 KiB; `truncated` says when it was cut. `timeout` is 1 to 60 seconds (default 15).
- `text` is returned for text, JSON, XML and JavaScript responses, otherwise `b64`. `path` is always `null`: the page cannot write files. The `dest` option is backend only.
- At most 2 downloads per plugin and 4 in total run at once. Errors reject with `code` set to values such as `scheme`, `blocked_address`, `timeout`, `network`, `too_large` or `busy`.

### Large downloads

These are new after 1.0.1: check for `api.download` first if your plugin should also run there.

**A file.** Framey saves it straight to the disk, says how far it is, and goes on by itself after a break:

```js
const film = api.download("https://example.com/film.webm", {
  to: "film.webm",
  onprogress: now => (words.textContent = now.part === null ? "…" : Math.round(now.part * 100) + "%"),
});
stopButton.onclick = () => film.stop();
try {
  const { root, path } = await film;
  video.src = await api.resource(root, path);
} catch (error) {
  if (error.code !== "cancelled") words.textContent = error.message; // "cancelled" is a press on Stop.
}
```

- `to` is a plain file name in your data folder. A file of that name is replaced only when the new one is whole. Until then nothing half-finished has that name.
- There is no fixed size limit. The headset always keeps 1 GB free. **For a file over 2 GB the person is asked first,** in Framey's window.
- `onprogress` gets `{state, bytes, total, part}`, at most four times a second. `total` and `part` are `null` when the server does not say the size. `state` is `waiting` (for its turn, or for the connection to come back), `running`, `asking` or `done`.
- After a break it goes on trying for about 10 minutes, at growing pauses of up to 30 seconds. If the file on the server has changed meanwhile, it begins anew: a file is never mixed from two versions.
- While it loads, **the person sees it on your plugin's page in Framey**, "Downloading film.webm, 1.2 of 1.9 GB", and can stop it there. Your plugin then gets `cancelled`.
- `sha256` is the fingerprint you expect. A file with another one never appears. **Give it when you know it:** some servers say neither the size nor where the file ends, and then nothing else can tell a whole file from one that broke off.
- It goes on while Framey's window is closed, and ends when your plugin is turned off. **Ask for the same address and name again to join it,** for example when your page opens anew. After a restart of Framey the same call goes on where it stopped, if the server allows that.
- `stop()` removes what has arrived. `stop(true)` keeps it, so that the same call goes on there later. Parts that nobody goes on with for a week are removed, a few minutes after Framey starts or when your plugin downloads again.
- At most 2 of your downloads run at a time and 4 of all plugins. Up to 6 of yours may wait or run. They do not count towards the 64 MB for `fetch` with `dest`.
- It rejects with `code` `no_space`, `fingerprint`, `said_no`, `no_window` (over 2 GB, and Framey's window is closed), `cancelled`, `http` (the server's answer was not a file), `compressed` (the server only sends it packed, and neither the name nor a `sha256` says that this is wanted), `busy`, `bad_dest`, `network` and the others of `api.fetch`.

**An answer to read.** `api.stream(url, {method, headers, body, timeout, signal})` resolves to a [`Response`](https://developer.mozilla.org/docs/Web/API/Response) as soon as the answer begins:

```js
const games = await (await api.stream("https://example.com/all-games.json")).json();
```

- `text()`, `json()`, `blob()` and `arrayBuffer()` wait for all of it, and `body` gives it piece by piece. Up to 4 MB are fetched ahead, then the server waits for you. If you read nothing for 30 seconds, the rest does not come and reading on is an error.
- `body` may be text, a file, bytes or a form of any size. `signal` takes an `AbortController`'s, to stop it.
- One answer may have up to 128 MB, and text or JSON up to 32 MB, because it stands in the memory of Steam's page. The answer's `content-type` decides. A larger or endless one ends with the code `too_large`, and the message says which limit it was.
- An answer that arrives compressed with gzip or deflate is unpacked for you. The limit counts what comes out.
- `timeout` and `signal` count from the first moment, also while the server has not answered yet.
- For what is larger, or what you want to keep, use `api.download`: it never fills the memory.

The addresses and redirects that are allowed are the same as for `api.fetch`, `home://` included. There may be 16 headers, with 8 KB in all. If you give no `User-Agent`, Framey sends `Framey/` and its version, because some servers refuse a request without one.

### Devices at home

A lamp, a TV or a media server in the person's own network. Your page can reach one after the person chose it in Framey's window.

[Home Lamp](../examples/home-lamp) is a whole plugin with one lamp and one button, to copy from.

Say in `plugin.json` what you need, up to 3 devices, and write `"api": 1` as in every new plugin:

```json
"home": {"lamp": {"label": "your lamp", "why": "Turns it on and off", "port": 80, "scheme": "http", "service": "_http._tcp"}}
```

`label` is required and completes "Choose …" (up to 40 characters). `why` is shown in the question (up to 60 characters). `scheme` is `http` (default) or `https`; `port` defaults to 80 or 443. `service` narrows the search to devices that announce themselves this way; without it the search shows every device that does. The person can also type an address.

```js
const lamp = await api.home.choose("lamp");   // from a click on your own button; null means "Not now"
if (lamp) await api.fetch("home://lamp/api/on", {method: "POST"});
```

- **`api.home.choose(key)`** opens Framey's question and gives `{name}`, or `null` when the person says no or leaves. It rejects with `code` `needs_press` (nobody pressed something on your page in the last 5 seconds; one press is good for one question), `not_shown` (your page is not on the screen), `busy` (a question is open already), `no_window`, `home_not_asked` (the key is not in your `plugin.json`) or `home_missing`. Call it from a `click`: at `pointerdown` or `pointerup` the press does not count yet.
- **Framey draws your page anew when the person comes back from the question,** so `render` runs again before the answer arrives. Keep the answer in a variable of your plugin, or ask for the state in `render`, and do not write into elements from before.
- **`api.home.state(key)`** says what Framey knows, and asks the device nothing. `not_allowed`: the person has not chosen one. `away`: the headset is in another network. The others are how your last request ended: `ready` (it worked, or there was none yet), `missing` (it did not answer), `changed` (another device answered there), `certificate` (it showed another certificate) or `unknown` (Framey could not be sure, so the answer was no). **Only a new request finds out whether a device is back.** So keep the button that sends it in every state but `not_allowed`.
- **`home://<key>/<path>`** works in `api.fetch` with the same limits as other requests. It leads to that one device and port only, also after a redirect. A refusal has a `code` that begins with `home_`; then offer a button that calls `choose` beside your own.
- Your page never learns the address. What the device sends back is passed on unchanged and may contain it.
- The person sees and takes back a device under **Plugins**, your plugin, **Devices at home**. Removing the plugin takes its devices back too, and so does an update whose `plugin.json` no longer names them.

**This is a promise about your page, not a wall around your plugin.** The plugin's own Python program, `backend.py`, can reach devices at home without asking, as it can read the person's files. Please ask anyway: call `choose`, and tell the person what your program does. A page's script cannot press **Allow**, but like all pages it shares one page with Framey's window and could change what stands there, see [Security model](#security-model).

### Links

`api.openURL(url)` opens an `https` link in Steam's own window. If Steam does not take it, it goes to a browser that the person has installed; SteamOS comes without one. It resolves to `{requested: true}`: Steam shows the page, or the browser was asked. `browser_unavailable` means that neither worked, so show the address in your page then. It rejects with `code` set to `not_allowed`, `busy`, `rate_limited`, `timeout`, `browser_unavailable` or `bad_response`. A plugin may open 4 links in 10 seconds.

### Places in Steam

`api.steam.open(place, options)` takes the person to a place in Steam. An address of your own is not possible, and no place does anything by itself: nothing starts, is bought, removed or switched off.

| Place | Opens |
|---|---|
| `"game"`, with `{appId}` | The game's page in the library. The game must be in the library. |
| `"properties"`, with `{appId}` | The game's own settings. With `page` one of their pages: `"general"`, `"compatibility"`, `"updates"`, `"localfiles"`, `"language"`, `"betas"`, `"controller"`, `"shortcut"`, `"dlc"`, `"workshop"`, `"feedback"`, `"privacy"`, `"gamerecording"`, `"customization"`, `"performance"`. |
| `"achievements"`, with `{appId}` | The person's achievements in this game. |
| `"controller"`, with `{appId}` | What the controllers do in this game. |
| `"store"` | The front page of the Steam store. With `{appId}` the page of that game. |
| `"search"`, with `{text}` | What the store finds for these words. |
| `"library"` | The library. With `page` one of its tabs: `"allgames"`, `"installed"`, `"favorites"`, `"collections"`, `"greatonframe"`. |
| `"collection"`, with `{id}` | One of the person's collections, by the `id` that Steam gives it. |
| `"collections"` | All of them. |
| `"downloads"` | Steam's downloads. |
| `"settings"` | Steam's settings. With `page` one of their pages: `"system"`, `"internet"`, `"storage"`, `"bluetooth"`, `"display"`, `"power"`, `"audio"`, `"controller"`, `"keyboard"`, `"customization"`, `"accessibility"`, `"security"`, `"notifications"`, `"friends"`, `"downloads"`, `"cloud"`, `"ingame"`, `"compatibility"`, `"family"`, `"remoteplay"`, `"gamerecording"`, `"home"`, `"library"`, `"store"`, `"developer"`. Steam shows some of them only when they apply. |
| `"screenshots"` | The person's screenshots and recordings. |
| `"friends"` | Their friends, as a page of the Steam community. Steam has no chat window on the headset. |
| `"invites"` | Invitations from friends. |
| `"quick"` | The quick access card on Steam's bar. With `page` one of its pages: `"settings"`, `"performance"`, `"help"`, `"batteries"`. |
| `"menu"` | Steam's menu at the left. |
| `"power"` | Steam's menu for sleep, restart and shutting down. The person chooses there. |
| `"plugin"` | Your own page in Framey's window. For a button that you have [inside Steam](#inside-steam). |
| `"back"` | Back to where the person was before your plugin opened a place. |

```js
box.append(
  api.ui.button({
    label: "Show in library",
    onclick: () =>
      api.steam.open("game", { appId: 620 }).catch(error => {
        if (error.code === "not_in_library") return api.steam.open("store", { appId: 620 });
        api.notify({ title: "Steam did not open it", body: error.message });
      }),
  }),
);
```

- It works only within 5 seconds after the person pressed something on your plugin, and one press opens one place. Otherwise it rejects with `not_pressed`. After `not_in_library` nothing was opened, so the same press still counts for the rest of the 5 seconds, as in the example. A click made by a script is not a press.
- `"back"` works only while Steam is still at the place that your plugin opened last. If the person went on by themselves, it rejects with `moved_on` and Steam stays where it is.
- It resolves to `{opened}`: `true` when Steam's page went there, `false` when Steam was asked but nothing changed, `null` when Steam did not say.
- It rejects with `code` set to `bad_place`, `invalid_arguments`, `not_pressed`, `not_in_library`, `moved_on`, `place_gone` (this version of Steam has no way in, or no such page), `steam_unavailable`, `timeout`, `busy`, `rate_limited`, `not_allowed` or `unavailable` (a part of Framey is missing or does not answer). `message` is a sentence you can show. A plugin may open 4 places in 10 seconds.
- An update of Steam can take a place away. Keep your page useful without it.

### Steam facts

`api.steam.read` answers three fixed questions from what Steam already has in memory. It changes nothing and cannot run your code in Steam.

| Call | `data` |
|---|---|
| `api.steam.read("visibleApps")` | `{status, apps, visibleCount, truncated}`: up to 4,096 games Steam is showing. Not everything you own, and not what is running. |
| `api.steam.read("app", {appId})` | One game, or `status: "not_found"`. |
| `api.steam.read("focus")` | Which app and window Steam says has focus. `status` is `"empty"` when nothing does. It does not tell you which VR game is running. |

Each game is `{appId, steamDeckCategory, steamOsCategory, steamMachineCategory, steamFrameCategory}`. The categories are Steam's own raw numbers, or `null`. Framey does not know what each number means, so do not present them as ratings.

A reply is `{ok: true, available: true, source, data}`. A plugin may ask 10 times in 10 seconds. Failures reject with a `code` such as `rate_limited`, `target_unavailable` or `provider_timeout`. Be ready for them: this depends on Steam's own page, which can change.

### Downloads and running games

```js
api.steam.downloads.on("done", ({ name }) => api.steam.notify({ title: name + " is ready" }));
api.steam.games.on("started", ({ appId, name }) => api.call("profile", appId));
const all = await api.steam.downloads.now();
```

| Call | What you get |
|---|---|
| `downloads.now()` | The list of Steam's downloads on this headset, each `{appId, name, state, part, bytes, total, speed, seconds, ended, error}`. |
| `downloads.on("change", fn)` | The whole list, at once and each time something is different. |
| `downloads.on("begun" \| "done" \| "failed", fn)` | The one download that it happened to, from now on. |
| `games.now()` | The games that run, each `{appId, name}`. |
| `games.on("change", fn)` | The whole list, at once and each time a game starts or ends. |
| `games.on("started" \| "ended", fn)` | The one game. |

- **`state`** is `loading`, `paused`, `waiting` (in Steam's queue), `later` (planned for a time, or not in the queue), `done` or `failed`. `part` goes from 0 to 1. `speed` is in bytes a second and `seconds` is what Steam thinks is left; only the download that loads has them. `error` is Steam's own short English text for your log.
- **Each `on` gives back a function that ends it.** All of them end with your plugin. Without a listener nothing is asked of Steam.
- **At most four pieces of news a second.** Under `change` something in between may be left out, never the last.
- **It can only be read.** No plugin can start, pause or remove a download through Framey. `api.steam.open("downloads")` brings the person there.
- **A page hears only while Framey's window is there.** A part [inside Steam](#inside-steam) hears it with the window closed. In `backend.py` it is not there; hand on what you need with `api.call`.
- **Downloads of the person's other computers** are not in the list.
- `now()` rejects with a `code`: `steam_unavailable` (Steam is starting, for example), `missing` or `changed` (this version of Steam has it no longer, or in another way), `timeout`, `busy` or `disposed`. A listener waits until Steam is there again, without a word. When Steam has changed it stays silent, so keep your page useful without it.
- What somebody plays and loads is private. Framey writes it nowhere, and your plugin should have a reason if it does.

### Controls and trusted input

`api.ui` builds controls that take focus and respond to Enter and Space; sliders and lists also respond to the arrow keys. Each returns an element you append to `box`. Their words are in Noto Sans, as in the rest of Framey's window; the list named Steam's own font first until 1.1, which the window does not have.

| Control | Options |
|---|---|
| `api.ui.button({label, onclick, disabled, primary, css})` | `primary` styles it as the main action. |
| `api.ui.toggle({label, value, onchange, disabled, note})` | `onchange(boolean)`. |
| `api.ui.slider({label, min, max, step, value, oninput, onchange, disabled, format, note, marks, reset, exact})` | `format(value)` returns the shown text. The last three are explained [below](#what-a-slider-can-do-besides). |
| `api.ui.list({items, selected, onselect, multi, empty})` | `items` are `{id, label, sub, disabled}`. |
| `api.ui.group(...elements)`, `api.ui.focus(element)` | Row layout and focus helper. |

The quickest way to see them all: in Framey, "Add-on dev? Check here", then "Every control". Each one stands there beside the few lines that make it, and "Copy" takes those lines with you.

#### More controls

These are new after 1.0.1. Check for one before you use it if your plugin should also run there: `if (api.ui.dropdown)`. You get the element at once; Framey fetches the control's files the first time one is used, and draws it a moment later. What you set in between is kept.

| Control | Options | You can also set |
|---|---|---|
| `api.ui.dropdown({label, items, value, placeholder, onchange, disabled})` | One line that opens a list over your page. `items` are plain words or `{id, label, sub, disabled}`. `onchange(id)`. | `value`, `items`, `disabled` |
| `api.ui.text({label, value, placeholder, kind, lines, min, max, check, oninput, onchange, disabled})` | A field to type in. `kind` is `"text"`, `"number"` or `"password"`; `lines` above 1 makes room for longer text. `oninput(value)` runs while the person types, `onchange(value)` once when they press Enter or leave the field. `check(value)` returns what is wrong in words, or nothing: until it is right, `onchange` waits. `max` is the most letters, for a number the highest one. A `value` you set while the person is typing waits: what they type stays, and reaches you in `onchange`. Inside `oninput` you can change it at once. | `value`, `disabled` |
| `api.ui.check({label, value, onchange, disabled})` | A check box, for agreeing to something or picking several. `onchange(boolean)`. For a setting that works at once, use `toggle`. | `value`, `disabled` |
| `api.ui.order({label, items, value, onchange, disabled})` | A list the person can put in another order. `value` and `onchange(ids)` are the ids in their order. A saved order may be old: ids that are gone are left out, new items go to the end. `buttons` puts one or two small buttons of your own into each row, before its arrows: `[{label: "Remove", icon: "bin", onclick: id => …}]`. An item with `buttons` has those instead. Set `items` afterwards and the list stays open. | `value`, `items`, `disabled` |
| `api.ui.color({label, value, items, onchange, disabled})` | A colour, written as `"#5585ff"`. The person picks one or mixes it. With your own `items`, only those are offered. `onchange(color)`. | `value`, `items`, `disabled` |
| `api.ui.value({label, value})` | A label with a value beside it, to read. | `label`, `value` |
| `api.ui.tabs({label, items, value, onchange})` | Parts of one page. `items` are `{id, label, render(box), disabled}`; only the open one is drawn, anew each time. `onchange(id)`. | `value`, `items` |
| `api.ui.sections({label, items, value, onchange})` | A page with a list on its left and the open one's content beside it, for more parts than fit in tabs. Takes the same options as `tabs`, so you can change one word to try the other. In the small window the list is one line that opens. | `value`, `items` |
| `api.ui.progress({label, value, max, note})` | How far something is. `max` is 100 unless you say otherwise. Without a `value` it shows that work is going on. | `label`, `value`, `max`, `note` |
| `api.ui.spinner({label})` | Work that has no end to show. | `label` |
| `api.ui.row({label, note, icon, end, onclick, disabled})` | A line of your page. `end` is what stands at its end: words, a control, or a list of them. With `onclick` the row itself can be pressed. `icon` is the name of one of Framey's drawings, for example `clock`, `folder`, `globe`, `link`, `store` or `wrench`, or an element of your own. | `label`, `note`, `icon`, `end`, `disabled` |
| `api.ui.part({label, note, render, busy})` | A part of your page with a title. `render(box)` draws what is in it. If that goes wrong, only this part says so, with "Try again". `busy: true` shows beside the title that you are still working on it. | `label`, `note`, `busy`, `render` (draws it anew) |
| `api.ui.picture({label, src, height})` | A picture that shows that it is loading, and says so in words when it does not come, with "Try again". `label` is what it shows, for people who hear the page. `src` is an address, a promise of one such as `api.resource("data", "sun.svg")`, or a function that gives either. `height` is 180 unless you say otherwise. | `label`, `src`, `height` |
| `api.ui.pictures({label, items, value, height, onselect})` | A row of pictures to go through and pick from. `items` are `{id, label, src, disabled}`; only those on the screen are fetched. `onselect(id)`. | `value`, `items` |
| `api.ui.scroll({label, height, text})` or `({label, height, render})` | An area of its own for much to read. The arrow keys move it, and lead out of it at its end. | `label`, `height`, `text` or `render` |
| `api.ui.ticker({label})` | A name in one line. When it is too long, it moves while somebody points at it or at the control it stands on. It never moves by itself. | `label` |
| `api.ui.hints({items})` | A line that says what the buttons do. `items` are `{button, key, label, onpress}`. `button` is `x`, `y`, `view` or `menu`, and `key` is the key that does the same. With `onpress` it can also be pressed on the page, so nobody needs to have that button. `a`, `b`, `lb` and `rb` belong to Framey: you can name them, not listen for them. | `items` |

**Small things** that some of them take besides:

| Option | Where | What it does |
|---|---|---|
| `icon` | `button`, `toggle`, `slider`, and each item of `tabs` and `sections` | A drawing in front of the name, as in `row`. |
| `badge` | each item of `tabs` and `sections` | A small mark behind the name, such as `3`. It is read out too. |
| `items` in an item | `dropdown` | A group: `{label: "Fancy", items: ["Curly", "Gothic"]}`. Its things stand in the same list, with the group's name under them. |
| `render(box)` in an item | `pictures` | Draws the tile yourself, instead of `src`. |
| `clear: true` | `text` | A cross beside the field that empties it. |
| `alpha: true` | `color` | How much shows through can be chosen too. A mixed value then has eight digits, such as `"#5585ff80"`; one of the ready colours has six. |

**A line that explains:** `toggle`, `slider`, `dropdown`, `text`, `check`, `color` and `order` take a `note`, which stands under them and is read out with them. You can set it later, too: `field.note = "Saved"`.


```js
const size = api.ui.dropdown({
  label: "Size",
  items: ["Small", "Large"],
  value: "Small",
  onchange: value => api.call("set_size", value),
});
box.append(size);
size.value = "Large";
```

```js
box.append(
  api.ui.text({
    label: "Name",
    max: 40,
    check: value => (value.trim() ? "" : "Give it a name."),
    onchange: value => api.call("set_name", value),
  }),
);
```

```js
box.append(
  api.ui.tabs({
    label: "Settings",
    items: [
      { id: "sound", label: "Sound", render: part => part.append(api.ui.toggle({ label: "Mute" })) },
      { id: "about", label: "About", render: part => part.append("Made for the Steam Frame.") },
    ],
  }),
);
```

```js
box.append(
  api.ui.sections({
    label: "Settings",
    items: [
      { id: "sound", label: "Sound", render: part => part.append(api.ui.toggle({ label: "Mute" })) },
      { id: "games", label: "Saved games", render: part => part.append("Nothing saved yet.") },
    ],
    onchange: id => api.call("remember_section", id),
  }),
);
```

```js
const copy = api.ui.progress({ label: "Copying", max: 12 });
box.append(copy);
api.events.on("copied", count => {
  copy.value = count;
  copy.note = count + " of 12 files";
});
```

```js
box.append(
  api.ui.value({ label: "Battery", value: "80%" }),
  api.ui.check({ label: "Also on the charger", onchange: on => api.call("set_charger", on) }),
  api.ui.color({ label: "Light", value: "#5585ff", onchange: color => api.call("set_light", color) }),
  api.ui.order({ label: "Order of the tiles", items: ["Clock", "Music", "Weather"], onchange: ids => api.call("set_order", ids) }),
);
```

```js
box.append(
  api.ui.part({
    label: "Alarms",
    render: async part => {
      const alarms = await api.call("alarms");
      part.append(
        ...alarms.map(alarm =>
          api.ui.row({
            label: alarm.time,
            note: alarm.days,
            icon: "clock",
            end: api.ui.button({ label: "Remove", onclick: () => api.call("remove", alarm.id) }),
          }),
        ),
      );
    },
  }),
);
```

#### What a slider can do besides

```js
api.ui.slider({
  label: "Volume",
  value: 30,
  marks: [{ value: 0, label: "Quiet" }, 50, { value: 100, label: "Loud" }],
  reset: 50,
  exact: true,
});
```

`marks` are places on the rail; a press on one goes there. `reset` is the usual value: an arrow on the slider goes back to it, and so does Backspace. With `exact: true` the person can press the number, or Enter, and type another. All three call `onchange` like any other change. Framey 1.0 leaves them out and shows the slider.

#### Questions, menus and screens

`api.ui.ask({title, text, yes, no, danger})` asks a question on top of your page and gives you a promise:

```js
async function remove() {
  const sure = await api.ui.ask({
    title: "Remove this list?",
    text: "The games stay. Only the list goes.",
    yes: "Remove",
    no: "Keep",
    danger: true,
  });
  if (sure) await api.call("remove");
}
```

It is `true` only when the person presses the answer in `yes`. Back, Escape, leaving the page or turning the plugin off all mean `false`. If your page is not on the screen, nothing is asked and the promise fails, so a question never appears out of nowhere.

Framey writes the name of your plugin above the question, so that a person knows who asks. The X always closes the window, and your answer is then `false`. After a no you can ask something else or show the menu before this one, but **do not keep asking the same:** when your plugin opens a question or menu with the same `title` yet again right after two noes to it, Framey closes your page and says why, and the promise fails. Any other choice, or a press on your page, starts the count again. Leaving a menu without a choice counts as a no. Keep `title` to two lines; what is longer belongs in `text`. An answer has room for 40 letters.

`api.ui.menu({title, items})` opens a short list of things to do, right at the button or the list row that was pressed. You get a promise for the `id` that the person picks:

```js
box.append(
  api.ui.button({
    label: "More",
    onclick: async () => {
      const what = await api.ui.menu({
        title: "This list",
        items: [
          { id: "rename", label: "Rename" },
          { id: "remove", label: "Remove", danger: true },
        ],
      });
      if (what) await api.call(what);
    },
  }),
);
```

It is `null` when the person picks nothing: Back, Escape, a press beside it, leaving the page. Items take `id`, `label`, `sub`, `disabled` and `danger`, or are plain words. For a menu at a row, call it in the `onselect` of `api.ui.list`. A second press while a menu is open does nothing. An item may have `items` of its own: it opens them, Back leads to where the person was, and you get the `id` that was picked in the end.

`api.ui.screen({title, render})` puts a screen of your own on top of your page. `render(box, close)` draws what is on it, and you get a promise for what you give to `close`:

```js
async function add() {
  const name = await api.ui.screen({
    title: "New list",
    render: (box, close) => {
      const field = api.ui.text({ label: "Name", max: 40 });
      box.append(field, api.ui.button({ label: "Add", primary: true, onclick: () => close(field.value) }));
    },
  });
  if (name) await api.call("add", name);
}
```

It is `null` when the person leaves it: Back, Escape, the X, leaving the page. The rules for questions hold here too: it opens only while your page is on the screen, your plugin's name stands above the title, and one that comes back again right after two noes closes your page.

A choice made by the person calls `onchange`; a value you set does not. You can set the same values as often as you like, for example every second: an open list stays open. When a control is used wrongly, for example without `items`, it says so in its own place and in the console, and the rest of your page goes on.

The panel is used with a laser pointer and a controller, so keep targets large (48 px or more). A plain range input gets the panel's large styling when it has the class `fy-r`. Whether the Steam controller moves focus into these controls was not verified on a headset.

The arrow keys move between your controls by themselves, without anything from you. On your page Up and Down still change a number, a time, a slider or a choice, exactly as in Framey 1.0; Tab goes on from there. **Keys that your page uses are yours:** if your code reads which arrow was pressed, changes the page for it or moves the focus, Framey does nothing with that press, exactly as in Framey 1.0. `preventDefault()` is only needed where Framey cannot see it, for example when a listener was there before Framey's window opened and changes nothing on the page. Because reading is enough, a listener on the whole page keeps every arrow, even if it only waits for Escape; put such a listener on the control that it is for. In a web component, or any other text that can be written in, the arrows stay too. While a `<canvas>` or something with `role="application"` is in sight, Framey takes no key from your page and does not move between its controls.

Escape is one step back, also from a field inside a frame (`<iframe>`) on your page. If Escape means something else there, call `preventDefault()`.

Trusted input: `~/.config/framey/loader.json` may set `"trusted_input"` to `"off"`, `"auto"` or `"require"` (default `"auto"`). With `"auto"`, nothing is refused until the page has seen one real user input event (a click, key press or pointer press); after that, clicks and key presses that are not user input (synthetic events from a script) are ignored for `Framey.button`, `api.ui` buttons, toggles, sliders and lists, and notification action buttons, and counted as `untrusted_clicks` in diagnostics. `"require"` refuses them from the start. Whether controller input is a trusted event on the Steam Frame is unverified. The gate is not a security boundary: plugin code runs in the same page as the controls (see [Security model](#security-model)).

### Injection targets

`api.target(name)` returns `{css(key, text), js(key, code, teardown?), remove(key)}`. Items are added to the Steam page under your plugin's ownership and replaced when you call again with the same key. Keys match `[A-Za-z0-9_.-]{1,40}`. A plugin can hold at most 8 items, 64 KiB each and 256 KiB in total. `js` runs with `eval` in the page; `teardown` is evaluated when the item is removed or replaced.

The targets `main` (Steam's main page) and `bar` (the bottom bar) are available to every plugin in the current code. Other target names come from the developer table `dev.targets` in `~/.config/framey/developer` and exist only in developer mode. For Steam's other windows see [Steam's other windows](#steams-other-windows). Injected code has full access to Steam's page: install only plugins you trust.

### Inside Steam

> **Not switched on yet.** This version of Framey reads the field and never starts the file. What stands here was tried on a copy of Steam's pages, not in the headset, and may still change.

A plugin can put something on the page of every game and on Steam's home page, a tab into Steam's library, and a tab into Steam's side menu. On the headset that menu is the small card that a button on Steam's bar opens. For this it has a file of its own, named in `plugin.json`: `"steam": "steam.js"`. [examples/inside-steam](../examples/inside-steam) is a whole plugin that does all four.

```js
Framey.register({
  start(steam, api) {
    steam.game((box, game) => {
      box.textContent = "You are looking at " + game.name;
    });
    steam.home(box => {
      box.textContent = "Below your games";
    });
    steam.library({
      id: "mine",
      title: "My list",
      draw(box) {
        box.textContent = "A tab beside All games";
      },
    });
    steam.tab({
      id: "main",
      title: "My tab",
      icon: "M",
      draw(box) {
        box.textContent = "Hello";
      },
    });
  },
  dispose() {
    // optional: your own cleanup
  },
});
```

| Member | Use |
|---|---|
| `steam.game(draw)` | A place on the page of every game, below the button to play. `draw(box, {id, name})` fills it each time such a page opens. |
| `steam.home(draw)` | A place on Steam's home page, below its first row of games. `draw(box)` fills it each time the page opens. |
| `steam.library({id, title, draw})` | A tab in Steam's library, after Steam's own. `draw(box)` fills it each time the tab opens. |
| `steam.tab({id, title, icon?, draw})` | A tab in the side menu, after Steam's own. `draw(box)` fills it. `icon` is up to three characters, or a function that draws into a small box. The same `id` again replaces the tab. |
| `api.steam.windows`, `api.steam.style`, `api.steam.run` | [Steam's other windows](#steams-other-windows). Only here, not in `main.js`. |
| `api.id`, `api.call`, `api.events.on`, `api.fetch`, `api.stream`, `api.openURL`, `api.steam.notify`, `api.steam.open`, `api.steam.downloads`, `api.steam.games`, `api.headset` | As in [the api object](#the-api-object). `api.steam.open` counts a press in a box that you drew, also when the controller's OK button makes it. A question that you hang on Steam's page yourself, outside your boxes, counts only while its press is being handled, so open the place at once there. Everything else is only in `main.js`. |

- **The person is asked first,** once, before the plugin is turned on. Until the yes nothing of it runs, `main.js` and `backend.py` neither. A new version goes on by itself, unless it asks for more of Steam than before.
- Each of them gives back a function that takes it away again. `draw` may give back a function too: it runs before Steam takes your box away.
- `box` is an ordinary element. Use its own document for new elements, `box.ownerDocument.createElement(...)`, because a tab stands in another window than your file. Take out only what you put in yourself: when an element that Steam or React made is removed by hand, as with `element.remove()`, Steam shows an error in the place of its page as soon as that page closes. This holds for Decky plugins too.
- What you draw belongs to you, and goes with your plugin: when it is turned off, breaks, freezes Steam, or Framey ends. If `draw` fails, its box vanishes and Steam goes on. After three failures within five minutes Framey takes all your changes in Steam away until the plugin is turned on again.
- When something of yours fails to end as a page closes (for example the function that an effect gives back), three times, your plugin stays on, and its page in Framey says: "Part of it did not end. If Steam acts oddly, turn the plugin off and on." Tidy up first, and only then do what may fail.
- If Framey cannot find the place, because Steam has changed, nothing is drawn, and the rest of your plugin works.
- A page that is open already shows your place when it is opened next. The plugin's page in Framey says which of Steam's pages it changes.
- `main.js` and `steam.js` do not see each other. They meet in the backend: both can call it, and both hear its [events](#events), while they are open.
- Never keep Steam's page busy without a pause. A `MutationObserver` that changes what it watches is called again before Steam gets its turn: check first whether there is anything to change. After 100 rounds in one turn Framey calls yours only ten times a second, with all changes since, until it comes to rest.
- If your plugin freezes Steam, Framey ends it after a few seconds and turns it off. Its log then names the functions that ran, with their lines: look for "froze Steam and was ended in".
- `steam.js` is one plain script of at most 256 KB. It has a window of its own, and stays while Framey's window is closed.

#### Steam's other windows

Steam on the headset is about a dozen windows. From `steam.js` you can style each of them, and run code in it:

```js
Framey.register({
  async start(steam, api) {
    await api.steam.style("bar", "img { border-radius: 8px }");
    await api.steam.run("bar", () => {
      const hello = document.createElement("b");
      hello.dataset.hello = "";
      hello.textContent = "Hello";
      document.body.append(hello);
      return () => hello.remove(); // the way back
    });
  },
});
```

| Member | Use |
|---|---|
| `api.steam.windows()` | A list of `{name, open}`. |
| `api.steam.style(name, css)` | A style in every window of that name. |
| `api.steam.run(name, code, ...given)` | Runs a function, or a text, in every window of that name. A function gets what you give after it, as JSON. It sees nothing else of your file, because it runs over there. The answer has the `value` that the first window gave, also that of a promise. |

The names:

| Name | Window |
|---|---|
| `main` | Steam's large window: home, library, settings |
| `bar` | The bar below it |
| `side-menu` | The card that a button on the bar opens, with your tab from `steam.tab` |
| `main-menu` | Steam's own menu |
| `menu` | The small menus that open at a button or a game |
| `keyboard`, `notifications`, `volume`, `controllers`, `tooltip`, `footer` | What they say |
| `game` | Steam over a running game |
| `shared` | The hidden page in which Steam's code runs |

- **Each call answers, and none throws:** `{ok, open, value?, code?, error?, remove()}`. A window that is closed now is no mistake: `ok` is true and `open` is false, and your style or code comes when Steam opens it. The same if Steam closes it while your code still runs. A window that Steam does not have gives `code: "no_window"`.
- **Styles** come with the yes for your place in Steam. **Code** needs a question of its own, because it can reach everything in Steam, the login too. The first `run` puts that question on your plugin's card and answers `code: "asked"`. After the yes your plugin starts anew. After a no the answer is `"not_allowed"`, and the rest of your plugin works.
- **All of it goes with your plugin.** Framey takes styles out by itself. What code did, only you can undo: if it gives back a function, that is its way back. Framey calls it when your plugin goes or the person takes the yes back, and runs the code again whenever Steam opens that window anew. Steam may not have drawn anything in it by then, so do not count on finding a part of Steam's at once: a mistake there counts like one in `draw`. Only after a freeze the way back is not called.
- `remove()` takes one of them back earlier.
- Code may take 30 seconds. Its answer may have 256 KB, and so may its text on the way to the window, where it is packed: up to 150 KB is safe for ordinary code.
- Pages from the web, such as the Store, are not among the windows.

### Cleanup

Framey removes what it can track; the rest is yours.

- **Page:** the loader calls `dispose()` once when the plugin is disabled, removed, reloaded, updated, or when the panel is re-injected. After `dispose()` it removes the timers, intervals, listeners, raf callbacks, cleanup functions, notifications, injected items and page subscriptions made through `api`, removes the `Framey.el` and `Framey.button` nodes marked with your id, and ignores late replies. An exception in `dispose` shows a toast and does not stop other plugins.
- Anything created in other ways (`setInterval`, `addEventListener`, `MutationObserver`, WebSockets, globals) is not tracked: clean it up in `dispose()`.
- Your own promise continuations can still run after a render has been replaced or the plugin disposed. Track a disposed flag and render generation before appending UI or registering new resources. Both repository examples demonstrate this. Use one initialization promise for shared setup; do not resubscribe on every render.

### Failures

- A syntax error or a top-level exception stops that file and shows `Module <id> failed`. The plugin's card shows it as a **load** failure.
- An exception in `render`, or a rejected promise returned by it, shows `Module error: <message>` on your page and is listed as **render**. Rejected promises returned by registered page and mount renderers are contained too.
- Catch errors in detached asynchronous work yourself. Starting a promise inside a render without returning or handling it does not give the loader ownership of that rejection.
- A backend failure is listed as **backend** and is forgotten after the next successful call.
- Requests from the page to the loader core stop waiting after 55 seconds for `api.resource` and catalog reads/assessments, 15 seconds for other core calls such as the pickers, and 600 seconds for `api.fetch`, install, update, check and similar actions. The notice is `Framey core did not reply in N s`. The fetch request still has its own `timeout` (1 to 60 seconds). A page reply deadline does not cancel the underlying request.

## Backend: backend.py

An optional Python file. `call(method, arg)` handles every request; it may be `def` or `async def`.

```python
import framey_api as fy


def call(method, arg):
    count = fy.settings.get("count", 0)
    if method == "add":
        if isinstance(arg, bool) or not isinstance(arg, int) or not 1 <= arg <= 10:
            return {"error": "add takes a whole number from 1 to 10"}
        count += arg
        fy.settings.set("count", count)
    elif method != "get":
        return {"error": "unknown method"}
    return {"count": count}
```

A plain `def` call runs on the worker's event loop, so a slow synchronous call delays everything else in that worker, including `cancel` and `ping`. Use `async def` and `await` for waits and I/O.

### Backend hooks

Optional functions in `backend.py`. A hook receives its argument only if it declares a parameter.

| Hook | When | Limit |
|---|---|---|
| `startup(ctx)` | When the worker starts (first call, or first use after an idle stop or reload). | `startup_timeout` (default 10 s) |
| `migrate(ctx)` | Before `startup`, when the installed `version` or `data_version` differs from the last version that started successfully (not on the first start). The settings file is copied to `settings.json.premigrate` first and restored if the migration fails. | `startup_timeout` |
| `headset_sleeps()`, `headset_wakes(slept)`, `headset_power(now)`, `headset_network(online)` | While your backend runs, see [Sleep, power and network](#sleep-power-and-network). | 0.8 s before sleep, else 10 s |
| `unload(reason)` | Before the worker stops. `reason` is `reload`, `disable`, `update`, `idle`, `lru` (evicted for another worker), `shutdown` (loader stopping) or `uninstall`. | 3 s, or 1.5 s when Framey itself stops |
| `uninstall(ctx)` | When the plugin is removed. `ctx.purge` is true for "Remove and delete data". | 10 s |

`ctx` has `plugin`, `runtime`, `dirs`, `settings`, `log`, `from_version`, `to_version`, `data_from`, `data_to`, `purge` and `reason`. Stop the threads, sockets and subprocesses you started inside `unload`. When the worker exits, the loader also kills its process group on Linux, so child processes in that group are killed too.

### Work from the start of the headset

A backend normally starts with its first call. If yours has something to do before anybody opens its page, ask for that in `plugin.json`:

```json
"backend": {"start_with_framey": true}
```

```python
import asyncio

import framey_api as fy

work = None


async def look_after_things():
    while True:
        fy.settings.set("looked", fy.settings.get("looked", 0) + 1)
        await asyncio.sleep(600)


async def startup(ctx):
    global work
    work = asyncio.create_task(look_after_things())


def call(method, arg):
    return {"looked": fy.settings.get("looked", 0)}
```

- Framey starts it once Steam is up, one plugin after another, and only into memory that is free. It does not stop for being unused. If it had to rest for another plugin or found no room, it starts as soon as there is some.
- If it fails or ends by itself, Framey tries again after 10 seconds, 1 minute and 5 minutes. Then the plugin's page says so, and it starts at its next call.
- The plugin's page in Framey has a switch, **Works in the background**. Whoever turns it off can still use your plugin: it then starts with a call and stops after `idle` seconds, as without this line.
- So wait between two looks, as here, and keep nothing only in memory. An older Framey ignores the line.
- Decky plugins need no such line. Plugins made for Framey 1.0 start as they always did.

### framey_api

`import framey_api as fy` gives the following. The types are in [types/framey_api.pyi](../types/framey_api.pyi).

| Name | Use |
|---|---|
| `fy.PLUGIN`, `fy.API` | Plugin id and API generation (1). |
| `fy.runtime` | `framey`, `api`, `platform`, `python`, `plugin`, `version` (manifest), `plugin_dir`. No environment, tokens or other plugins. |
| `fy.dirs.config` / `.data` / `.runtime` / `.logs` | Your folders, created on first access. Production worker startup requires a secure runtime root. A directly constructed SDK can have a missing runtime path; only in that case other SDK folders remain usable while runtime access raises an error. |
| `fy.settings.get/set/update/delete/all/reset` | JSON settings in `dirs.config/settings.json`. Atomic writes; at most 256 KiB and 200 keys; key names up to 64 characters. |
| `fy.log.debug/info/warning/error(msg, *args)` | Writes `plugin.log` in `dirs.logs` (256 KiB, 3 files kept, 2048 characters per line, 20 lines per second; excess lines are counted and dropped). Warnings and errors are also echoed to stderr. |
| `fy.events.emit(name, payload)` | Sends an event to the page (see [Events](#events)). Returns `False` when dropped. |
| `await fy.fetch(url, method=, headers=, body=, timeout=, max_bytes=, dest=)` | Same rules as the page, plus `dest="data:<name>"` or `dest="runtime:<name>"` to save the body to a file (up to 20 MB per file, 64 MB per destination folder). Raises `FrameyApiError(code, message)`. |
| `await fy.download(url, "film.webm", method=, headers=, body=, sha256=, on_progress=)` | Saves a file of any size in `dirs.data` and returns its path, see [Large downloads](#large-downloads). `on_progress` gets `{"state", "bytes", "total"}`. When your call is cancelled, for example because its time ran out, what has arrived stays, and the next `fy.download` goes on there. |
| `fy.progress(part, text)`, `fy.Stopped` | How far a function is that the page runs, see [Long work](#long-work). Returns `False` outside of one. Works in threads that `asyncio.to_thread` starts, too. |
| `await fy.resource_url(root, path, ttl=)`, `await fy.resource_revoke(url)` | URLs for files under `data`, `config` or `runtime`. |
| `await fy.picked()` | What the person picked for this plugin: `[{root, path, name, write, here, files?}]`. `path` is the real one, for `open()`. |
| `await fy.list_dir(root, path="", hidden=, dirs_only=, exts=)` | Lists a folder under `data`, `config`, `media` (`/run/media/<user>`) or a `file_roots` folder. The reply's top-level `roots` is a list of `{id, label}` and does not show `media`; `media` can still be listed by name. |
| `await fy.steam_notify(title, body="", picture=, press=, sound=, popup=, duration=)` | A message shown by Steam, also while Framey is closed, see [Messages in Steam](#messages-in-steam). Raises `FrameyApiError(code, message)`. |
| `await fy.headset_state()` | How the headset is now, see [Sleep, power and network](#sleep-power-and-network). |
| `fy.companion(name)` | Path of an installed companion, see [Companions](#companions). |
| `fy.migrate.keys(mapping)`, `.move(src, dst, overwrite=)`, `.copy_once(src, dst, marker)`, `.snapshot()` | Idempotent helpers for migrations. `keys` renames settings keys that do not exist yet. |
| `fy.FrameyApiError` | Exception with `.code` and `.message`. |

The helpers are conveniences, not a sandbox: a backend can read any file its user can read.

### Worker limits

Each plugin with a `backend.py` runs in its own worker process. Limits, with defaults:

| Limit | Value |
|---|---|
| Worker start | On the first call, or by itself with [`start_with_framey`](#work-from-the-start-of-the-headset). Stopped after `backend.idle` seconds without calls (default 120, 10 to 3600), unless `keepalive` or `start_with_framey` is true. |
| Start on waking | `backend.start_on_wake`: true starts it when the headset wakes, if there is room, see [Sleep, power and network](#sleep-power-and-network). |
| Call timeout | `backend.timeout`: 10 s by default, 1 to 60 s. |
| Startup timeout | `backend.startup_timeout`: 10 s, 1 to 60 s. |
| Concurrency | `backend.concurrency`: 1 call at a time by default, 1 to 8. Further calls wait in a queue of 16; then `busy`. |
| Memory | `backend.memory_mb`: 32 by default, clamped to 16 to 64. It is the most your worker may grow by after it has started. While others run you may get less, see [Sharing memory](#sharing-memory). If the limit cannot be applied, the worker runs without it: `limits_applied` is false in the loader's status and Diagnostics shows `limits_warning`. |
| Workers at once | As many as fit in memory: about eight small ones that are in use, and more when most of them are quiet. **Settings > Advanced > Memory** has a switch for one plugin at a time. |
| Threads | Each gets a 1 MB stack, not the usual 8 MB. |
| Long work | `api.run`: 32 at once and 96 waiting, without a time limit, see [Long work](#long-work). |
| Host calls | At most 4 outstanding per worker (fetch, resource, files). |
| Protocol lines | 1 MiB per line. Arguments and results at most 768 KiB. |
| Stderr | Captured to `worker.err` in `dirs.logs`; rotated to `worker.err.1` after 64 KiB. |

The worker runs at low priority, may open 1024 files (more with `resource.setrlimit`), produces no core dumps and cannot gain privileges, so `sudo` fails inside a backend. Its environment is limited to `PATH`, `HOME`, `LANG`, `LC_ALL`, `TZ`, `XDG_RUNTIME_DIR` and `TMPDIR`. Its working directory is your data folder. Temporary files made with Python's `tempfile` go to a folder of your own on disk, which is emptied when the worker starts and ends. Do not write to `/tmp` directly: on this headset that is memory. Output printed to stdout goes to stderr.

When a call times out, the caller gets `backend call timed out after N s; module not responding`. The loader sends `cancel` and then a `ping` with 2 seconds to answer. If the worker answers, only that call is abandoned. If it does not, the worker is killed. Three crashes within 5 minutes mark the plugin **failed** until it is reloaded; restarts after crashes wait 1, 5 and then 30 seconds.

### Administrator rights

Almost no plugin needs them. One that does can have them. The person turns them on with a switch on the plugin's card, which is **off at first**. So your plugin always has to run without them too, and say on its page what does not work then.

**What the person sees.** Installing asks nothing about it: the Store shows an orange mark, "Administrator rights", with one sentence about what yours does with them, or for a whole backend that it can do everything on the headset. After that the switch stands on the plugin's card and above its page, with the same sentence. Turning it on is the whole yes. Turning it off stops your part at once, and so do turning the plugin off, removing it and removing Framey. An update leaves the switch as it is.

There are two ways to make such a plugin. Both work only from Framey's Store: a zip, a link, a folder or GitHub updates give no rights.

**1. A service of your own.** The best way if a small program has to go on working while Framey is closed. Put an ordinary systemd service file into a folder of your package, with everything that it starts beside it:

```
plugin.json
main.js
backend.py
root/my-clock.service
root/clock.py
```

Nothing in `plugin.json` speaks of it. The [entry in the Store](../catalog/README.md) does:

```json
"administrator": {
  "service": "root/my-clock.service",
  "words": { "@CONFIG@": "~/.config/my-clock/settings.json" },
  "does": { "en": "This one sets the headset's clock." }
},
"must_know": ["administrator"]
```

- `service` is the file in the package. Its name is the name of the service, in small letters. Take one that is yours alone: Framey refuses a name that already has a folder in `/var/lib` without a service of that name.
- Everything else in that folder goes to `/var/lib/NAME/`, here `/var/lib/my-clock/clock.py`. That is what your `ExecStart` names. Only the administrator can change it there.
- `words` are places that you leave open in the service file. Each is written `@WORD@` and stands for a place in the person's home folder, so that your service finds the settings that your page writes. Leave it out if you need none.
- `does` is the sentence beside the switch, up to 110 letters. English is needed, other languages are welcome.

Framey changes nothing else. Your service runs as you wrote it, with the limits in your own file, so set some: `NoNewPrivileges=yes`, `MemoryMax=` and `ProtectHome=read-only` are a good start. What has to be undone when it ends belongs in `ExecStopPost=`. Tell your page how it is through a file in `RuntimeDirectory=`; that folder is gone when the switch is off. If your service writes a log, call it `/var/log/NAME.log`, because Framey deletes that one with the plugin's settings. A new version that does not start is taken back, and the one before it runs again.

If somebody set your service up with an installer of your own, the card says so. Turning the switch on takes that service over, so it never runs twice.

[Battery Limit](https://github.com/EpicGazel/frame-battery) by EpicGazel is made this way.

**2. Your whole backend.** For a plugin whose `backend.py` itself needs the rights while its page is in use:

```json
"framey": {"min": "1.1"},
"backend": {"administrator": "backend"}
```

The Store's entry then says `"administrator": "backend"`.

- While the switch is off, the same backend runs as every other one does, as the person.
- While it is on, the backend and every program it starts run as `root`, without a fence. The orange warning says that your plugin can then do everything on the headset. So take the first way if a small service is enough.
- `HOME` is `/root` then. The person's account is in `FRAMEY_ACCOUNT`. A file that you write into their home folder belongs to `root`, so give it to them with `os.chown`.
- `fy.settings` and `fy.dirs` work as usual and have their own place there. Framey brings settings and files along each time, however many, as long as there is free space. They lie on the headset's large disk while the switch is on. What you print goes to `worker.err` in the usual log folder.
- Memory is limited to 1 GB for the backend with its programs. They count apart from the 150 MB of Framey.
- What you changed in the system stays when the switch goes off, so undo it in `unload`.
- Your page runs as before and gets no right.

While you make the plugin, start your service by hand on your own headset. Everything but the switch itself can be tried that way.

### Sharing memory

Framey and all backends together should stay under 120 MB, because the system slows down and then ends Framey as a whole when it uses too much. So the backends share what is free. Programs you start have no limit of their own. Framey, all backends and all programs together may use 150 MB; Linux moves what nobody used for longest to swap, so a large program is slow rather than stopped. If swap is full too, Linux ends a program first, then a backend, and Framey last. So keep programs few and small.

- **A new backend needs room.** Before anybody has to stop, backends that nobody has called for ten seconds give memory they do not use back to Linux; they go on running, and their next answer takes about 0.01 seconds longer. If that is not enough, Framey stops an idle one (reason `lru`): **the one unused for longest first, those with work of their own after the others, one called in the last minute after these, and the one whose page is open last of all.** One that started by itself and was never used makes room before all of them. Framey keeps a backend that has run for less than 30 seconds. One with `keepalive`, one that answers a call and one that has a program running are never stopped for the memory of another plugin. So use `keepalive` only for work that has to go on: each one leaves less room for the others. If there is still no room, the call waits up to 5 seconds. Then Framey may also stop a backend that has only just started, if it has no job of its own. If that does not help either, the call fails with a message that says who is busy.
- **Your backend runs out of memory.** The call fails with "This plugin ran out of memory. Framey is making more room for it: try again." Framey then starts your backend again with more room once nothing is running, so what it held only in memory is lost. While a program of yours runs, it gets the room without a new start. This happens at most 5 times in 5 minutes, and does not count as a crash. If there is no more room to give, the message is "This plugin needs more memory than the N MB it may use."
- **So save what matters** with `fy.settings` or in your data folder, and be ready to be started again at any time. `keepalive` keeps it running while others need room, once it has been used. It still ends when the person turns it off or updates it, when it runs out of memory, or when only one plugin at a time may run.

Protocol, for tool authors only: the loader and the worker exchange one JSON object per line on stdin and stdout. The loader sends `startup`, `migrate`, `call`, `uninstall`, `unload`, `ping`, `cancel` and `host_reply` with an integer `id`; the worker answers with `{"re": id, "ok": true, "result": ...}` or `{"re": id, "ok": false, "error": {...}}`, and sends `emit` and `host` messages of its own.

## Companions

A companion is a helper program that the plugin needs, downloaded on request. Declare it in `plugin.json`:

```json
"companions": [{"name": "tool", "version": "1.2.0", "platform": "linux-aarch64", "asset": "tool-linux-aarch64.tar.gz", "sha256": "<64 hex digits>", "size": 123456, "exec": ["tool"]}]
```

- `asset` ends in `.tar.gz`, `.tgz` or `.zip`. `size` is 1 to 20,000,000 bytes. `exec` lists up to 8 paths inside the archive.
- The user starts the download with **Download <name>** on the **Plugin tools** page. The loader takes the asset from a GitHub release of your own repository (tag `v<version>`, `<version>` or the installed tag). Other hosts are refused.
- The archive's size and SHA-256 must match the manifest. If GitHub publishes a digest for the asset, it must agree too. This is an integrity check, not a signature.
- The archive is unpacked into `~/.local/share/framey/<id>/bin/<name>-<version>/`. Companions never run as root.
- `framey_api.companion(name)` returns `<folder>/<name>` if that file exists, otherwise the folder. It does not read the `exec` list. Raises `FrameyApiError("not_installed")` when none is installed.

## Installing

- **Folder:** copy or link the folder into `plugins/`. It appears in **Plugins** as "Needs starting"; pick it and press **Start**.
- **Zip:** an `https://` link to a `.zip` entered on the **Plugin tools** page, or a zip file installed with the Framey App. `plugin.json` must be at the top of the zip or inside one top folder. Limits: the zip at most 20 MB, though the packing tool stops at 5 MB; 2000 files and folders; each file at most 5 MB; 20 MB unpacked in total; paths at most 8 components, with no absolute path, no `..` and no backslash. Files marked executable stay executable.
- **URL:** the zip link must be `https://` and resolve to a public address; each redirect must also be `https://`. The download is abandoned after 45 seconds. The **Plugin tools** page asks for confirmation first, naming the host and saying the plugin runs with your permissions.
- **Store folder:** a folder with a valid `plugin.json` in `store/<id>/` can be installed from the **Plugin tools** page. This is separate from the [Store](using.md#store).

An install is staged in `.stage-<id>` and swapped in; the previous copy is kept as `.old-<id>` until the swap succeeds. A failed unpack leaves the working plugin untouched. An install is refused when the target folder is a link or an update is waiting to be finished. A zip install writes regular files only; it does not create links.

## Updates and versions

Updates run only when the user taps. Checking never installs.

- **Source.** The update source is the `.source` file or else `source` in `plugin.json`. Only GitHub is supported.
- **Check.** *Check for updates* on the **Plugin tools** page asks GitHub for the head commit of the source branch and reports an update when it differs from the installed commit. A protected component is compared by its newest release tag instead. Automatic checks run once a day while the Settings preference `autocheck` is on (on by default); they never install. The Versions list shows releases.
- **Channel.** Prereleases of plugins are offered only on the `prerelease` channel. People choose it with **Plugin test versions** in **Settings > Updates**, on the second page; **Test versions** there is about Framey itself and changes nothing for plugins. `"channel": "prerelease"` in `~/.config/framey/loader.json` still works too, together with developer mode. The stable channel ignores prereleases. This also checks the candidate package manifest version, so a prerelease cannot bypass the gate through a branch commit or stable-looking release tag. Repairing the same already installed prerelease identity is allowed.
- **Install.** The archive of the chosen release or commit is downloaded over `https`, checked like a zip, and then swapped in. GitHub publishes no checksum for these archives, so there is none to compare. After every successful update, repair or version install, the previous copy is kept as `.old-<id>` for **Restore previous version**, until **Keep this version** deletes it or a later update replaces it. A repair of the same version keeps the older kept copy. If the new version does not start, the previous copy is restored and the update reports why.
- **Kept and replaced.** The plugin folder is replaced as a whole, so store data outside it. Settings, data, logs and the enabled state are not touched. The update keeps `.source` and writes `.version` and `.identity.json`.
- **Downgrades** need a confirmation under **Versions**. **Update** never goes back: if your newest code has a lower version number than the installed one, or none Framey can read, it stops and changes nothing. A frozen plugin is not updated until it is unfrozen.
- **Store plugins** are pinned to one exact copy. **Versions** and **Repair** refuse them; they are updated from the Store.
- **Linked plugins.** Framey never changes a folder you linked. Update, a version install and a repair refuse it with "This plugin is a link to a folder of your own, so Framey does not change it." Update all skips it.
- **Protected components** (`privileged`) move only forward. They are installed from a signed GitHub release (a `.tar.gz` and a `.sig` asset checked with `ssh-keygen` against the root-owned `allowed_signers` file next to `installed`). The loader then runs exactly `sudo -n <helper> update` (or `rollback`) with no shell and no password. An update counts as finished only when the root-owned `installed` file reports the new version; otherwise it is a **partial update** with Retry, Check again and Restore previous version. Batch update skips protected components with the reason `protected: updates from its own card`.

The Framey App sets up the protected updater once, asking for the password once. The loader never stores a password.

## Maintenance status

The **Plugin tools** page can show how a project is maintained. It is based on GitHub's data and on one declaration you can make.

| Label | Shown when |
|---|---|
| Archived repository | GitHub reports the repository as archived (GitHub's flag; a plugin cannot declare it). |
| Maintainer-declared unmaintained | The upstream `plugin.json` contains the declaration below. |
| Recent activity / No recent activity | The latest commit or release is inside / outside the window. |
| Unknown | Not enough data, no GitHub source, or the check failed. |

Declare it in the `plugin.json` of your repository (at the source path, not the installed copy):

```json
"maintenance": {"status": "unmaintained", "by": "maintainer name or handle", "note": "optional, up to 300 characters", "date": "2026-01-31"}
```

`status` must be exactly `unmaintained`, `by` is required, `date` (`YYYY-MM-DD`) is optional. Any other value is ignored. The check runs on demand and, if the Settings preference `maint.enabled_background` is on (off by default), in the background. The activity window is `maint.window_days`, 30 to 1825, default 365.

## Lifecycle

- **Load.** At startup each enabled plugin with a `main.js` is evaluated once, and its page appears. The backend does not start until it is first called; that of a plugin made for Framey 1.0 starts with Framey.
- **Disable / enable.** The page is disposed and the backend stops (reason `disable`). Data is kept. The disabled list is in `~/.config/framey/settings.json`.
- **Reload.** A plugin's **Reload** (or **Restart** on its **More** page, or **Reload modules** for all of them) disposes the page, stops the backend (reason `reload`) and evaluates `main.js` again. The backend starts again on its next call.
- **Hide and freeze.** Hide removes the shortcut only; the plugin keeps running. Freeze blocks updates until it is unfrozen.
- **Update.** Described above. The new files are loaded only after the swap.
- **Settings and versions.** When another version of your plugin goes in, the settings folder stays as it is and the new version starts with it. If it does not start, the whole folder is put back, not only `settings.json`. So an update may convert the settings, and nobody loses them:
  - Each version from before keeps a copy of the settings as they were. **Go back** brings them back when the two versions have a different `data_version`, or when the older one does not start with the newer settings. So raise `data_version` when the older version could not read what the new one writes.
  - What is replaced or left behind gets a folder of its own beside the settings, `~/.config/framey/plugins/<id>.settings-<version>/`. For each plugin the ten newest stay, and the one that waits to come back. Your plugin need not do anything for this, and should leave these folders alone.
  - An ordinary update from the plugin's own source makes no such folder. A file, a version picked on the page, and **Go back** do, whatever the numbers say.
  - Only the config folder is kept this way. Data, runtime files and logs stay as the version before left them.
- **Rollback.** Whenever a kept `.old-<id>` copy exists (after an update, repair, version install, downgrade or partial protected update), **Restore previous version** swaps it back. **Keep this version** deletes it.
- **Uninstall (Remove).** Runs `uninstall(ctx)`, then deletes the folder (or removes the link, never its target). **Remove and delete data** also deletes the four standard folders (config, data, runtime, logs). Plain removal keeps them.
- **Standard folders.** Created on first use with mode 0700, never inside `plugins/`: config `~/.config/framey/plugins/<id>/`, data `~/.local/share/framey/<id>/`, runtime `<runtime root>/framey/<id>/`, logs `~/.local/state/framey/<id>/`. The runtime root is `$XDG_RUNTIME_DIR` when it is set, otherwise `/run/user/<uid>` if that is a real directory owned by your user with mode 0700. If neither applies, the production supervisor refuses backend startup before launching a worker. There is no `/tmp` fallback. The SDK's lazy missing-runtime-path behavior in isolated tests does not bypass this production requirement.

## Security model

Framey is failure containment, not a security sandbox. Treat any installed plugin as trusted code. Ordinary plugins run as the same user as the loader; their backends can read and write any file that user can, and their pages run in Steam's page with full access to it.

- Backends get no privileges (`no_new_privs`) and a limited environment, but are not isolated from the user's files. They run with the same user ID and have no seccomp, landlock or bwrap restriction. A child process that calls `setsid` escapes the process-group kill.
- Page code of all plugins shares one JavaScript realm with the loader's page code. Framey keeps tokens in closures and freezes plugin objects, which stops accidents, not a hostile plugin. The `trusted_input` gate is not a security boundary.
- The loader runs `sudo` only for a `privileged.helper` under `/etc/` of a package that was verified against the root-owned `allowed_signers` file. Ordinary plugins never get `sudo`.
- Page fetches and downloads refuse non-public addresses and non-HTTPS links, except to a [device at home](#devices-at-home) that the person allowed. Python backends are not held to this: they reach the home network without asking. File access from pages is limited to the plugin's data folder, `file_roots` and [what the person picked](#files-and-folders-anywhere).
- Plugin injection into `main` and `bar` (see [Injection targets](#injection-targets)) can change Steam's own page.
- If a plugin gets in the way, turn on **Settings > Advanced > Start without plugins**, press Framey's icon five times within ten seconds for a card that offers the same, or create the empty file `~/.config/framey/safe`: Framey then starts without plugins (safe mode) so you can disable or remove them.

## Developer tools

Developer mode is switched on in **Settings > Advanced > Developer mode**, or by the file `~/.config/framey/developer` (a JSON object, may be `{}`). A file that cannot be parsed, or is over 4 KB, still switches developer mode on, and its `targets` are then ignored. It adds the **Developer** page, which opens from **Developer tools** right under the switch, and enables:

- **Hot reload** (per plugin, Developer page): reloads a plugin when its files change, watching with inotify where available and polling otherwise. Each switch turns itself off after an hour without changes; at most 8 plugins at a time. Files named `.stage-*`, `.old-*`, `.git`, `__pycache__`, `*.swp` and `*~` are ignored.
- **Inspect from a computer** (Developer page): shows Steam's and Framey's pages in the inspector of Chrome or Edge on another computer, without a command. Turn the switch on and type the address that appears, such as `192.168.1.23:7070/abcd-efgh`, into the browser. It lists the pages by name: *Framey* is the window with your plugin's page in it, *Steam's shared page* is where most Decky plugins run. Press one, and its inspector opens. Whoever has the address can see and control what Steam shows, so use it only at home and only while you need it: nothing between the headset and the computer is encrypted. Only computers in the same home network get in, and only with the last part of the address, which is new each time. It ends after an hour, with the switch, with developer mode, when Framey ends, and when the headset joins another network. The page says whether a computer is connected. The way over SSH is behind **With SSH instead**.
- **Inside Steam** (Developer page): three tools that show how Steam's pages are built. All go off when Framey or Steam starts again and when developer mode is turned off. Framey sends nothing of this to Steam for anybody who is not in developer mode.
  - *Valve's own menus* shows the parts of Steam that only Valve's staff see. They are unfinished and can go wrong. Some of them show only when Steam's own developer mode is on too. Your account is not changed; only Steam and SteamVR on this headset are told otherwise. What you change inside these menus stays changed when the switch goes off.
  - *React in the console* adds `FrameyReact` to Steam's main window, for the inspector that you open with **Inspect from a computer**. `FrameyReact.of($0)` lists the React parts around the element you chose, the nearest first, each with its `name`, `props`, `state` and `element`. A selector works too: `FrameyReact.of(".some-class")`. `FrameyReact.find("text")` lists the parts with those words in their name or in a text they were given, in all of Steam's windows. It lists at most 100. Nothing in Steam is changed, and Steam does not have to start again.
  - *React's own tools* shows the tree of React's parts in a window on your computer. The computer needs [Node.js](https://nodejs.org). There, run `npx react-devtools` and leave it open. In a second terminal run `ssh -L 8080:127.0.0.1:8080 -R 8097:127.0.0.1:8097 steamos@<headset>`, which also brings the inspector to `http://127.0.0.1:8080`. Close your game, then press **React's own tools**. Steam's windows close and open again. What your computer sends runs inside Steam with all its rights. Press it again to end it; Steam does not have to start again for that.
- **Try a build** (Developer page): installs one change to Framey that is still being looked at, by the number or link of its pull request. Nobody has accepted such a build, and it runs as Framey itself, so go on only if you know and trust who made it. Framey shows the exact commit, checks the download like any update and keeps the version you had before you tried anything, also when you try a second build: **Settings > Updates > Versions and notes > Roll back**. If Framey does not open afterwards, press **Install / Update** in the Framey App on your computer. While you try a build, **Settings > Updates** says its number. **Check for updates** offers the finished version again. If that one has a lower number than the build, Framey asks first, and the daily check does not mention it.
- **Steam debug addresses** (Developer page, **Inspect from a computer** > **With SSH instead**): lists the pages of Steam's Chromium debugger on port 8080. The page reports whether the port listens beyond loopback.
- **Diagnostics** (Developer page): a JSON snapshot with the loader version, worker states, per-plugin counters and recent loader log lines. Recognized private paths and sensitive values are hidden; review the excerpt before sharing it. Plugin code cannot call it directly.
- **Plain `http` links** are allowed in `api.fetch` and in backend `fetch`.
- The developer table `dev.targets` (extra injection targets).

Reload your plugin after each edit if hot reload is off.

## Minimal example

`plugins/counter/plugin.json`:

```json
{"id": "counter", "name": "Counter", "version": "1.0.0", "short": "Count", "framey": {"min": "1.0.2"}, "data_version": 1}
```

`plugins/counter/main.js`:

```js
Framey.register({
  render(box, api) {
    const out = Framey.el("font-size:24px;margin-top:12px", "Loading...");
    const show = r => (out.textContent = r.error ? "Error: " + r.error : "Count: " + r.count);
    box.append(
      Framey.el("font-size:28px;font-weight:700", "Counter"),
      out,
      Framey.button("Add one", "height:60px;margin-top:16px", () => api.call("add", 1).then(show)),
    );
    api.call("get").then(show);
  },
});
```

`plugins/counter/backend.py`:

```python
import framey_api as fy


def call(method, arg):
    count = fy.settings.get("count", 0)
    if method == "add":
        if isinstance(arg, bool) or not isinstance(arg, int) or not 1 <= arg <= 10:
            return {"error": "add takes a whole number from 1 to 10"}
        count += arg
        fy.settings.set("count", count)
    elif method != "get":
        return {"error": "unknown method"}
    return {"count": count}
```

Copy it to `~/framey/plugins/counter`, then open **Plugins > Counter** and press **Start**. The count is kept in `~/.config/framey/plugins/counter/settings.json`. For translations, pages, events and file pickers, read `examples/starter`.

## Check and pack a plugin

To have your plugin in the Store, see [Get your plugin into the Store](get-listed.md). You need nothing from this section for that.

`tools/framey_plugin.py` checks a plugin folder and builds a ZIP to share. Run it from a copy of this repository's branch `experimental`. It never runs your plugin and never goes online.

```sh
python3 tools/framey_plugin.py validate lamp
python3 tools/framey_plugin.py validate lamp --framey-version 1.0.2 --platform linux-aarch64
python3 tools/framey_plugin.py pack lamp --output lamp-1.0.0.zip
```

The second form also asks whether that Framey on that kind of headset would accept it. Both commands print JSON. Exit codes: `0` good, `1` not valid or not compatible, `2` wrong use, `3` a file problem.

**What it checks:** `plugin.json` is strict and complete, Python has no syntax errors, and paths and sizes are within the installer's limits. It does not check JavaScript syntax, and it cannot tell whether a program you ship suits the headset.

**What goes in the ZIP:**

- `plugin.json`, `main.js`, `backend.py`, a `README`, and licence files.
- Ordinary web, text, picture, font, Python and data files in `assets`, `locales`, `lib`, `vendor`, `licenses` and `docs`.
- A generated `framey-package.json` listing every file with its size and SHA-256.

Everything else is left out and named under `omitted`. Hidden files, `node_modules` and caches never go in. Read that list, and check your own pictures and documents for anything private: the tool cannot judge that.

The output file must not exist yet, must end in `.zip`, and must be outside the plugin's folder. The same source always gives the same ZIP. Its SHA-256 proves the file is unchanged, not who made it.

## Not supported

- **Decky plugins as they are.** See [Decky plugins](decky.md) for what Framey can convert, and how to port your own.
- **Saving from the page, or calling another plugin.** Keep state in the backend. `api.call` reaches only your own.
- **Starting helper downloads or signed updates from a plugin.** Only Framey's own pages can.
- **React.** Bring your own if you need it. Framey has none.
- **Backends in other languages.** Python only. Ship other programs as [helpers](#companions).
