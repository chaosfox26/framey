# Decky plugins

Framey can run some plugins made for [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader). Most were made for the Steam Deck, so today expect a mixed result. This support is an experiment and is off until you turn it on.

Framey is independent of Decky Loader and is not affiliated with or endorsed by it.

[Try one](#try-one) · [What to expect](#what-to-expect) · [What works in a converted plugin](#what-works-in-a-converted-plugin) · [Convert a ZIP yourself](#convert-a-zip-yourself) · [Port your own plugin](#port-your-own-plugin)

## Try one

1. Open **Settings > Decky plugins** and turn on **Use Decky plugins**. The first time, Framey downloads its Decky support, which can take a minute. "Decky support is not available for download yet" means what it says: nothing is wrong with your headset.
2. Press **Decky Store** and pick a plugin and a version.
3. Optional: **Inspect compatibility** downloads that version and looks inside without running it.
4. Press **Review experimental import**, read the notice, then **Import experimental profile**.

It then appears under **Plugins** like any other. Turning Decky support off stops these plugins and keeps them installed.

"Installed" means Framey accepted the package and its background part started. It does not mean every button works.

If a plugin takes more than a second to start or to answer, its page says so. If the start then fails, the page says why.

**To get a newer version**, remove the plugin and import it again. Leave **Delete its settings too** off to keep its settings. Do the same with a plugin you imported with an older Framey: it keeps the old limits until you import it again.

Please report problems to [Framey](https://github.com/chaosfox26/framey/issues), not to Decky or the plugin's author.

## What to expect

Framey refuses a package before running anything if it:

- asks to run as administrator,
- contains programs built for a particular processor,
- downloads more programs later, or
- is over 5 MB, or has unusual paths, links or file sizes.

On 28 December 2026 the Decky Store had 121 plugins. We read all of them and ran none, so this is a judgement, not a test:

| Plugins | Our judgement |
|---|---|
| 11 | Should work in Framey now |
| 98 | Need something Framey does not have yet |
| 12 | Made for hardware or programs the Steam Frame does not have |

Nobody has yet confirmed one working fully on a Steam Frame.

These things do not work in any converted plugin today:

- Changing Steam's own pages, such as adding a badge to a game in the library.
- Reading Steam's internal data, or finding out which game is running.
- Working before you first open the plugin. Its page starts when you open it.
- Steam Deck hardware, such as its fan, power limits and screen settings.

**What is contacted.** Opening the Decky Store reads [its public list](https://plugins.deckbrew.xyz/plugins). Inspecting or importing downloads that one version, and checks it against the list's SHA-256. Framey says it is Framey, does not send download counts, and waits when the server asks it to slow down.

## What works in a converted plugin

For plugin makers. Framey does not include Decky, React or Decky's controls. It has its own small stand-ins, which cover part of what Decky offers.

| Area | Works | Does not |
|---|---|---|
| Drawing | Function and class components, common hooks, context, refs | `lazy`, `Suspense`, error boundaries |
| Controls | Panel sections, buttons, fields, toggles, sliders, dropdowns, text fields, dialogs, simple menus, pages with a side menu | Tabs, progress bars, reorderable lists, carousels |
| Calls | `call` and `callable`, for as long as they take; the older `serverAPI` calls | More than 64 unfinished at once |
| Events | Any name, capitals included, with several values | More than 50 a second, or over 16 KiB each |
| Pages | Your own routes, in a Framey dialog | Steam's routes and page patches |
| Notifications | Text and up to three buttons | Custom content, icons, sounds |
| Downloads | `fetchNoCors` to public `https` addresses, up to 512 KiB | Home-network addresses. A larger reply is an error, never a cut-off file |
| Pictures | PNG files packed in the plugin: 64 of them, 256 KiB each, 512 KiB in all | Packed CSS, fonts and SVG files |
| Several script files | `.js` files under `dist/`: 64 of them, 2 MiB each, 8 MiB in all | Packages loaded by name, or from the web |
| Python | `decky` paths, logger, events, settings; `_main`, `_unload` and the other hooks | Moving old settings, administrator rights |

A plugin that uses something missing says which feature it needed.

- **Long jobs.** A download or scan goes on when the page is closed, and Framey does not rest the plugin meanwhile. If the plugin is turned off or removed, its jobs end.
- **Between uses.** The Python part starts when you first open the plugin, then keeps running. When Framey needs [room for another plugin](plugins.md#worker-limits), it may stop one and start it again later. Plugins with jobs of their own, such as a timer, a thread or a `_main` that never ends, are stopped last.
- **One built-in fix.** Storage Cleaner's delete function has a known fault. Framey replaces it, only in the exact version it recognises. The original file is not changed.
- **Original files** stay under `vendor/decky` in the plugin's folder, with their licences. `decky-provenance.json` records where they came from and the checksum of each file.

## Convert a ZIP yourself

From a copy of this repository's branch `experimental`, with the SHA-256 the store shows for that version:

```sh
python3 tools/framey_decky.py inspect plugin.zip --sha256 HASH
python3 tools/framey_decky.py import plugin.zip --sha256 HASH --id my-plugin --output my-plugin
```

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
| `toaster` | `api.notify` |
| `openFilePicker` | `api.pickFile`, `api.pickFolder` |
| `useQuickAccessVisible` | `api.visible`, `api.onVisible` |
| `plugin.json` flags, `package.json` | Framey's [`plugin.json`](plugins.md#pluginjson) |

Two differences to plan for: a backend starts on its first call and stops after two quiet minutes unless you set `keepalive`, and it never has administrator rights.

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
