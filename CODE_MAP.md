# Code map

Where things live inside Framey, for people changing it. If you only want to call Framey from a plugin, read [API_MAP.md](API_MAP.md).

Every code file has one row here. `python3 tools/maps.py` says which rows are missing or gone. With `--write` it adds new files at the end, drops gone ones and refreshes the **Uses** column: which other files of Framey a file needs. The jobs are written by hand and kept.

Tests are not listed. They are in `tests/`, named after what they test.

## How it fits together

```text
Steam's browser pages                       Your user account, one background service
┌──────────────────────────────┐            ┌────────────────────────────────────────┐
│ bar.js      the Framey icon  │            │ framey.py   starts and updates Framey   │
│ inject.js   the window frame │ ◄────────► │ fy_*.py     one job each                │
│ fy-*.js     pages, plugin API│  debug     │     │                                   │
│ plugin main.js               │  port 8080 │     └─► fy_worker.py, one per plugin    │
└──────────────────────────────┘            │             plugin backend.py           │
                                            └────────────────────────────────────────┘
```

1. `framey.py` finds Steam's pages through the local debug port. `fy_session.py` puts the page scripts in them.
2. A page sends a request with a secret token. The token says who is asking: Framey itself or one plugin.
3. `fy_access.py` checks the token, and `fy_calls.py` passes the request to the file that answers it. [API_MAP.md](API_MAP.md) lists which module answers what.
4. A plugin's own calls go to its worker, a separate process that can crash without taking Framey down.

**Trust.** The last table of the API map says for each request who may ask: Framey's own window, a plugin, or anyone. A press on the icon needs no token. This stops accidents, not a hostile plugin: page code shares Steam's page, and a backend runs as your user.

**Modules fail alone.** `framey.py` loads each `fy_*.py` with `use(name)`. If one is missing or broken, `use` returns nothing, that feature says so, and the rest still starts. If so much is broken that the window cannot open, a repair card in Steam says so.

## Start here

`framey.py` is what the service runs. The rest of this group is what it needs to reach Steam and answer it.

| File | Job | Uses |
|---|---|---|
| `framey.py` | Starts Framey, loads the other files, and updates or repairs Framey itself. | `fy_cdp`, `fy_core_layout`, `fy_fetch`, `fy_frontend`, `fy_github`, `fy_install`, `fy_jobs`, `fy_names`, `fy_net`, `fy_rescue`, `fy_session`, `fy_startup`, `fy_surface`, `fy_unfinished_install`, `fy_updates` |
| `fy_names.py` | The list of which file owns each shared name, and what each file must have to count as whole. | - |
| `fy_core_layout.py` | Says which files make up a complete Framey, without running any of them. | - |
| `fy_startup.py` | Starts the optional parts one by one, so one that fails cannot stop the rest, and ends them. | `fy_config`, `fy_decky_runtime`, `fy_dev`, `fy_panel`, `fy_session` |
| `fy_config.py` | What you chose in the settings, and the files that only you can change. | `fy_access`, `fy_iso`, `fy_state` |
| `fy_state.py` | Reads, checks, saves and repairs `settings.json`. | `fy_plugins` |
| `fy_cdp.py` | The link to Steam's pages: lists them, opens one, and checks that the port belongs to this user. | - |
| `fy_session.py` | Looks after one Steam page: loads Framey into it, checks it is still there and passes on its requests. | `fy_access`, `fy_backends`, `fy_calls`, `fy_cdp`, `fy_config`, `fy_frontend`, `fy_iso`, `fy_jobs`, `fy_plugins`, `fy_rescue`, `fy_surface`, `fy_way_in` |
| `fy_frontend.py` | Puts together the scripts that Framey loads into Steam's pages. | `fy_access`, `fy_config`, `fy_decky_runtime`, `fy_plugins`, `fy_session`, `fy_surface` |
| `fy_access.py` | Decides who may ask what, by the secret token each request carries. | `fy_cdp`, `fy_config`, `fy_decky_runtime`, `fy_files`, `fy_platform`, `fy_plugins` |
| `fy_calls.py` | Sends each request to the file that answers it, and lets only one change run at a time. | `framey`, `fy_access`, `fy_backends`, `fy_browser`, `fy_catalog`, `fy_config`, `fy_decky_runtime`, `fy_dev`, `fy_diag`, `fy_files`, `fy_frontend`, `fy_install`, `fy_jobs`, `fy_maint`, `fy_media`, `fy_net`, `fy_panel`, `fy_plugins`, `fy_report`, `fy_rescue`, `fy_state`, `fy_steam`, `fy_store`, `fy_surface`, `fy_targets`, `fy_updates`, `fy_way_in` |
| `fy_platform.py` | The one place that knows what Framey expects from Steam, SteamVR and SteamOS. | - |

## When something is broken

| File | Job | Uses |
|---|---|---|
| `fy_rescue.py` | The repair card: says in Steam why Framey's window cannot open, and offers a way back. | `fy_calls`, `fy_surface` |
| `fy-rescue.js` | Draws that card. | loaded on its own |
| `fy_way_in.py` | Keeps one visible way to open Framey when a part of Steam it used is gone. | `fy_panel`, `fy_platform`, `fy_surface` |
| `fy_unfinished_install.py` | Finishes at the next start what a power cut left half done. | `fy_surface` |

## The window's place

| File | Job | Uses |
|---|---|---|
| `fy_panel.py` | Decides where Framey's window goes and moves it. | `fy_config`, `fy_overlay`, `fy_overlay_browser`, `fy_overlay_helper`, `fy_panel_trouble`, `fy_platform` |
| `fy_panel_trouble.py` | Decides when to stop trying the separate window and open inside Steam instead, and says why. | `fy_platform` |
| `fy_surface.py` | Knows which window shows Framey now, and sends it messages. | `fy_access`, `fy_cdp`, `fy_config`, `fy_frontend`, `fy_plugins`, `fy_rescue`, `fy_session`, `fy_unfinished_install` |
| `fy_overlay.py` | The SteamVR calls for Framey's own window. | `fy_platform` |
| `fy_overlay_helper.py` | Runs those calls in a small process of its own, so a SteamVR crash cannot take Framey down. | `fy_overlay` |
| `fy_overlay_browser.py` | Opens, shows, hides and closes the browser page behind that window. | `fy_cdp`, `fy_platform` |
| `fy_iso.py` | Can run Framey's page scripts apart from Steam's. Off unless you turn it on. | - |

## Plugins and their backends

A backend is a plugin's optional Python part. Each one runs in a process of its own, called a worker.

| File | Job | Uses |
|---|---|---|
| `fy_plugins.py` | Reads the plugins folder: each plugin's description, source, version and data folders. | `fy_pkg`, `fy_store` |
| `fy_backends.py` | The front door to the workers for the rest of Framey: start, call, check and stop. | `fy_access`, `fy_calls`, `fy_config`, `fy_decky_runtime`, `fy_frontend`, `fy_plugins`, `fy_store`, `fy_supervisor`, `fy_surface` |
| `fy_supervisor.py` | Looks after all workers: queues calls, notices crashes and decides when each one rests. | `fy_backend_events`, `fy_backend_process`, `fy_backend_requests`, `fy_backend_room`, `fy_backend_rules`, `fy_backend_start`, `fy_config`, `fy_plugins`, `fy_proto`, `fy_store` |
| `fy_backend_start.py` | Brings one backend up, and first updates its saved settings when its version changed. | `fy_backend_rules`, `fy_config`, `fy_plugins`, `fy_store` |
| `fy_backend_process.py` | Starts and ends the worker process itself, and keeps what it printed when it failed. | `fy_proto` |
| `fy_backend_room.py` | Decides whether one more backend fits in memory, and explains it when none does. | `fy_backend_memory`, `fy_backend_rules` |
| `fy_backend_memory.py` | Measures how much memory each backend really uses and shares what is left. | - |
| `fy_backend_rules.py` | What a plugin may ask for its backend, such as time and memory, and the most it can get. | - |
| `fy_backend_events.py` | The queue of messages from backends to their pages. | `fy_proto` |
| `fy_backend_requests.py` | Answers what a backend asks Framey for: downloads, files, media links and the log. | `fy_backend_rules`, `fy_proto` |
| `fy_worker.py` | The program inside a worker: loads one `backend.py` and runs its calls. | `fy_proto` |
| `fy_proto.py` | The one-line JSON messages between Framey and a worker. | - |
| `fy_sdk.py` | Builds the `framey_api` module that a backend imports. | `fy_store` |
| `fy_store.py` | Each plugin's folders, saved settings, log and copies of old settings. | - |
| `fy_files.py` | Lists folders for the file picker, only inside the folders that are allowed. | `fy_config`, `fy_store` |
| `fy_media.py` | Turns a plugin's file into a link that its page can show. | `fy_files`, `fy_proto` |
| `fy_net.py` | Downloads for plugins, with limits on address, size and time. | `fy_config`, `fy_files` |
| `fy_browser.py` | Opens a web link for a plugin. | `fy_access`, `fy_net`, `fy_platform`, `fy_plugins` |
| `fy_targets.py` | Adds a plugin's styles and scripts to Steam's pages, and puts them back after a reload. | `fy_config`, `fy_surface` |
| `fy_steam.py` | Decides who may ask about Steam's games, and how often. | `fy_access`, `fy_platform`, `fy_steam_data`, `fy_steam_transport` |
| `fy_steam_data.py` | The few fixed questions about Steam's games, and checks on the answers. | `fy_platform` |
| `fy_steam_transport.py` | The connection used to ask Steam those questions. | `fy_cdp`, `fy_steam_data` |

## The Store and installing

| File | Job | Uses |
|---|---|---|
| `fy_catalog.py` | Answers the Store page: the list, one plugin's details, and the start of an install. | `fy_catalog_compat`, `fy_catalog_feed`, `fy_catalog_format`, `fy_catalog_install`, `fy_catalog_job`, `fy_catalog_notes`, `fy_decky_runtime`, `fy_pkg`, `fy_plugins` |
| `fy_catalog_feed.py` | Downloads the Store's list, keeps the last good copy and waits when a server asks for it. | `fy_catalog_format`, `fy_config`, `fy_net`, `fy_pkg`, `fy_store` |
| `fy_catalog_format.py` | Reads a Store list and refuses anything in it that is not as it should be. | `fy_net`, `fy_pkg`, `fy_store` |
| `fy_catalog_compat.py` | Says in plain words whether a listed plugin suits this Framey and this headset. | `fy_pkg`, `fy_plugins` |
| `fy_catalog_notes.py` | Tells which plugins somebody really tested on a Steam Frame, and what they found. | `fy_catalog_format`, `fy_pkg` |
| `fy_catalog_install.py` | Installs one plugin from the Store, or puts everything back the way it was. | `fy_backends`, `fy_catalog_compat`, `fy_catalog_feed`, `fy_catalog_format`, `fy_config`, `fy_install`, `fy_pkg`, `fy_store` |
| `fy_catalog_job.py` | Follows a running install: how far it is, and stopping it while that is still safe. | `fy_catalog_format`, `fy_pkg` |
| `fy_install.py` | Puts plugin folders in place, swaps, restores and removes them, so that a power cut breaks nothing. | `fy_backends`, `fy_config`, `fy_net`, `fy_pkg`, `fy_plugins`, `fy_store` |
| `fy_pkg.py` | The rules for `plugin.json`, version numbers, ZIP files and helper programs. | - |
| `fy_fetch.py` | Downloads one file, with a time limit for the whole of it. | `fy_net` |
| `fy_github.py` | The questions Framey asks GitHub. | - |
| `fy_maint.py` | Asks GitHub whether a plugin's project is still looked after. | `fy_jobs`, `fy_plugins` |

## Updates

| File | Job | Uses |
|---|---|---|
| `fy_jobs.py` | The update buttons on a plugin: check, update, keep this version, try again, go back. | `fy_backends`, `fy_frontend`, `fy_github`, `fy_install`, `fy_maint`, `fy_plugins`, `fy_protected`, `fy_surface`, `fy_update_words` |
| `fy_updates.py` | The front door to the files below. If one of them is missing, only its part stops. | `fy_update_base`, `fy_update_check`, `fy_update_record`, `fy_update_words` |
| `fy_update_check.py` | Finds which versions exist, and which of them you may choose. | `fy_config`, `fy_github`, `fy_plugins`, `fy_update_base`, `fy_update_words` |
| `fy_update_apply.py` | Puts a chosen version in place, and brings the old one back when that fails. | `fy_backends`, `fy_github`, `fy_install`, `fy_plugins`, `fy_update_base`, `fy_update_keep`, `fy_update_words` |
| `fy_update_keep.py` | Keeps a plugin's one earlier copy safe meanwhile. | `fy_install`, `fy_update_base`, `fy_update_words` |
| `fy_update_batch.py` | Update all: plans it, then updates one plugin after another. | `fy_config`, `fy_github`, `fy_install`, `fy_plugins`, `fy_update_base`, `fy_update_words` |
| `fy_update_auto.py` | Decides when the daily check is due, and runs it. | `fy_config`, `fy_jobs`, `fy_plugins`, `fy_update_base`, `fy_update_record`, `fy_update_words` |
| `fy_update_record.py` | Remembers what the last check found, for the dot on the icon and the messages. | `fy_config`, `fy_plugins`, `fy_surface`, `fy_update_base` |
| `fy_update_companion.py` | Downloads the extra program that a plugin says it needs, after checking it is the right one. | `fy_pkg`, `fy_plugins`, `fy_update_base`, `fy_update_check`, `fy_update_words` |
| `fy_update_words.py` | Says in plain English what went wrong with an update. | - |
| `fy_update_base.py` | What the update files share: errors, version rules and progress. | `fy_config`, `fy_install`, `fy_pkg`, `fy_plugins`, `fy_surface`, `fy_update_words` |
| `fy_protected.py` | Updates for a plugin with a signed administrator part, such as Fan Control. | `fy_backends`, `fy_config`, `fy_github`, `fy_install`, `fy_jobs`, `fy_plugins`, `fy_update_base`, `fy_update_keep`, `fy_update_words` |

## Reports and tools for makers

| File | Job | Uses |
|---|---|---|
| `fy_report.py` | Writes a draft of a problem report. Sends nothing by itself. | `fy_platform`, `fy_redact` |
| `fy_redact.py` | Hides private details in text before anyone sees it. | `fy_redact_words` |
| `fy_redact_words.py` | Finds private words in ordinary sentences, such as "password is ...". | - |
| `fy_diag.py` | A snapshot of how Framey is doing, for developer mode. | `fy_config`, `fy_platform`, `fy_plugins`, `fy_redact`, `fy_surface` |
| `fy_dev.py` | Reloads a plugin when its files change, and lists Steam's pages. For developer mode. | `fy_calls`, `fy_config`, `fy_install`, `fy_platform` |

## Page scripts

These run inside Steam's browser pages. "Panel" scripts are joined into one and loaded in the order that `PANEL_JS` in `framey.py` gives.

| File | Job | Uses |
|---|---|---|
| `bar.js` | The Framey icon on Steam's bottom bar. | loaded on its own |
| `fy-badge.js` | The update dot on that icon. | loaded on its own |
| `inject.js` | Starts Framey in the page: the one safe line to the service, and small tools the others share. | panel |
| `fy-registry.js` | Gives each plugin its own handle, and takes everything back when the plugin goes. | panel |
| `fy-shell.js` | The window's frame, and the way from one page to the next. | panel |
| `fy-launcher.js` | The strip of tiles above Steam's bar. | panel |
| `fy-home.js` | The three tabs, Plugins, Store and Settings, and where you were. | panel |
| `fy-home-kit.js` | The look of the window: rows, buttons, and how one screen follows another. | panel |
| `fy-home-plugins.js` | The Plugins tab: the list, and everything you can do to one plugin. | panel |
| `fy-home-store.js` | The Store tab: finding a plugin, seeing whether it suits this headset, and adding it. | panel |
| `fy-home-settings.js` | The Settings tab: updates, Decky plugins, advanced pages and help. | panel |
| `fy-fit.js` | The words on a plugin's card about whether it suits this headset. | panel |
| `fy-api.js` | The `api` object that each plugin gets. | panel |
| `fy-ui.js` | Buttons, switches, sliders and lists for plugins. | panel |
| `fy-pages.js` | Extra pages, full-screen pages and overlays made by plugins. Left out in safe mode. | panel |
| `fy-picker.js` | The file and folder chooser. | panel |
| `fy-modules.js` | The detailed plugin tools: versions, order, repair, install from a link. | panel |
| `fy-settings.js` | The detailed settings pages. | panel |
| `fy-catalog.js` | The older, detailed Store page, and the frame around the Decky Store. | panel |
| `fy-report.js` | The problem report page. | panel |
| `fy-dev.js` | The Developer page. Loaded only in developer mode. | loaded on its own |
| `fy-optional.js` | Loads the page half of Decky support, and unloads it when it changes. | panel |
| `fy-strings-en.js` | English words for the detailed pages. | panel |

## Fan Control

Part of Framey, but a plugin like any other: Framey runs without it. Framey does not install it yet; the Framey App does, from a signed release. Its [README](modules/fan/README.md) explains the cooling and its safety limits. "Administrator" below means it runs as root, outside Framey.

| File | Job | Uses |
|---|---|---|
| `modules/fan/main.js` | The page: what the fan is doing, the profiles, and an editor to make your own. | - |
| `modules/fan/backend.py` | Reads temperature and fan speed, saves your profiles and passes on which one you chose. | - |
| `modules/fan/fan-apply.py` | Administrator: checks the chosen profile, starts it, and goes back to Valve's control when it fails. | - |
| `modules/fan/install-root.sh` | Administrator: installs the parts that control the fan. | - |
| `modules/fan/uninstall-root.sh` | Administrator: removes them and gives cooling back to Valve's own program. | - |
| `modules/fan/update-helper.sh` | Administrator: installs a signed update, or goes back to the version before. | - |
| `modules/fan/root-lib.sh` | Steps that the administrator scripts share. | - |
| `modules/fan/selftest-root.sh` | Administrator: a test on a headset that stops the fan's program on purpose, to see that Valve's control takes over. | - |
| `modules/fan/tools/sign-release.sh` | Builds and signs a release. Uploads nothing. | - |
| `modules/fan/tools/check-release-files.sh` | Checks that a release is complete and holds no secret key. | - |

## Optional Decky support

Off by default and downloaded when you turn it on. Only the four `fy_decky_*.py` files belong to Framey itself; the rest is that download.

| File | Job | Uses |
|---|---|---|
| `fy_decky_runtime.py` | The front door: downloads, checks and loads Decky support, and answers its requests. | `fy_decky_manager`, `fy_decky_package`, `fy_decky_update`, `fy_plugins` |
| `fy_decky_manager.py` | Turns it on and off, and remembers which copy is installed. | `fy_decky_runtime`, `fy_plugins` |
| `fy_decky_package.py` | Checks a downloaded copy and puts its files in place. | `fy_decky_runtime`, `fy_plugins` |
| `fy_decky_update.py` | Moves it to a newer version, or back to the one before. | `fy_decky_runtime`, `fy_pkg` |
| `decky_runtime/__init__.py` | Marks the folder as a package. Starts nothing. | - |
| `decky_runtime/runtime.py` | The one way in to everything below. | `decky_runtime/catalog`, `decky_runtime/code`, `decky_runtime/compat`, `fy_catalog`, `fy_decky_runtime` |
| `decky_runtime/catalog.py` | Answers the Decky Store page: the list, looking inside a package, and starting an import. | `decky_runtime/feed`, `decky_runtime/install`, `fy_catalog`, `fy_net`, `fy_pkg`, `fy_store` |
| `decky_runtime/feed.py` | Reads Decky's public list of plugins and checks it. | `fy_catalog` |
| `decky_runtime/importer.py` | Turns a Decky package into a Framey plugin, keeping the original files. | `decky_runtime/catalog`, `fy_catalog`, `fy_pkg` |
| `decky_runtime/install.py` | Puts that new plugin in place and starts it, or leaves nothing behind. | `decky_runtime/importer`, `fy_backends`, `fy_catalog`, `fy_install`, `fy_store` |
| `decky_runtime/code.py` | Short permits to load a plugin's script files, for plugins made of several. | `decky_runtime/http`, `fy_access`, `fy_media`, `fy_plugins` |
| `decky_runtime/http.py` | A small server on the headset that hands those files to Steam's browser. | `fy_media` |
| `decky_runtime/client.js` | The way in for the page half. | - |
| `decky_runtime/frontend/store.js` | The Decky Store page. | - |
| `decky_runtime/compat/decky_backend.py` | Decky's Python calls, for a plugin's backend. | - |
| `decky_runtime/compat/decky_calls.py` | Lets a call to a Decky backend take as long as it needs. | - |
| `decky_runtime/compat/decky_log.py` | Decky's logger, written to the plugin's Framey log. | - |
| `decky_runtime/compat/decky_patches.py` | One fix for one exact version of one plugin. | - |
| `decky_runtime/compat/decky-host.js` | Runs one Decky plugin's page and joins the parts below. | - |
| `decky_runtime/compat/decky-frame.js` | The separate frame that page lives in, and cleaning up after it. | - |
| `decky_runtime/compat/framey-view.js` | A small drawing engine that works like React. | - |
| `decky_runtime/compat/decky-controls.js` | Framey's own versions of the buttons and fields that Decky plugins use. | - |
| `decky_runtime/compat/decky-dialogs.js` | Pop-up dialogs. | - |
| `decky_runtime/compat/decky-menus.js` | Pop-up menus. | - |
| `decky_runtime/compat/decky-sidebar.js` | Pages with a side menu. | - |
| `decky_runtime/compat/decky-routes.js` | Full pages that a plugin adds. They stay in its frame. | - |
| `decky_runtime/compat/decky-navigation.js` | Outside web links. | - |
| `decky_runtime/compat/decky-toasts.js` | Turns Decky's short messages into Framey notifications. | - |
| `decky_runtime/compat/decky-bridge.js` | Carries a plugin's calls, events and downloads to Framey and back. | - |
| `decky_runtime/compat/decky-modules.js` | Loads plugins made of several script files. | - |
| `decky_runtime/compat/decky-assets.js` | Pictures packed in a plugin. | - |
| `compat/decky-source.js` | A helper for makers who move their Decky plugin to Framey by hand. | - |

## Examples

Small plugins to copy from. Each folder has a README.

| File | Job | Uses |
|---|---|---|
| `examples/hello-plugin/main.js` | The page of the smallest useful plugin: a slider and a greeting. | - |
| `examples/hello-plugin/backend.py` | Its backend: remembers the slider. | - |
| `examples/starter/main.js` | The page of a fuller example: controls, a second page, events, a file picker and translations. | - |
| `examples/starter/backend.py` | Its backend: checks every request, saves settings and runs a job that reports progress. | - |
| `examples/decky-style/source.js` | The page of a plugin written the Decky way. | - |
| `examples/decky-style/backend.py` | Its backend: counts finished sessions. | - |
| `examples/decky-style/build.py` | Joins that page with `compat/decky-source.js` into one file. | - |
| `examples/decky-style/main.js` | The result. Do not edit it; run `build.py`. | - |

## Tools and types

For makers and for people changing Framey. The headset does not need them.

| File | Job | Uses |
|---|---|---|
| `tools/framey_plugin.py` | Checks a plugin and packs it for release. | - |
| `tools/framey_decky.py` | Checks or converts a Decky ZIP from the command line. | - |
| `tools/check_steam.py` | After a SteamOS or Steam update, checks that the things Framey relies on are still in Steam's files. | `fy_platform` |
| `tools/pack_core.py` | Writes `core-files.txt`, the list of files that make up Framey, and builds its package. | - |
| `tools/pack_decky_runtime.py` | Builds the Decky support download. | - |
| `tools/maps.py` | Checks this page and the API map against the code. | - |
| `.github/ci/offline_assessment.py` | Runs the Decky checks on GitHub with the network blocked. | - |
| `eslint.config.mjs` | Rules for the check on mistakes in page scripts. | - |
| `playwright.config.mjs` | How the window is tested in a browser. | - |
| `types/framey.d.ts` | Types for a plugin's page. | - |
| `types/framey_api.pyi` | Types for a plugin's backend. | - |
| `types/framey-development.d.ts` | Types used only while checking Framey's own page code. | - |
| `types/fy_decky_catalog.pyi` | Types used only while checking the Decky Store code. | - |

## Who owns which data

Only the owner writes it. Everyone else asks the owner. The map check fails if an owner's code stops mentioning its file.

| What | Owner | Where |
|---|---|---|
| Which plugins are off, hidden, frozen or reordered, and your preferences | `fy_state.py` | `~/.config/framey/settings.json` |
| Store source and saved listing | `fy_catalog_feed.py` | `~/.config/framey/catalog.json` |
| Answers from GitHub about projects | `fy_maint.py` | `~/.config/framey/maint.json` |
| Whether Decky support is on, and which copy | `fy_decky_manager.py` | `~/.config/framey/decky-runtime.json` |
| Saved Decky listing | `decky_runtime/catalog.py` | `~/.config/framey/decky-catalog.json` |
| A plugin's log | `fy_store.py` | `~/.local/state/framey/<id>/plugin.log` |
| What a crashing backend printed | `fy_backend_process.py` | `~/.local/state/framey/<id>/worker.err` |
| How a plugin's version was obtained | `fy_pkg.py` | `~/framey/plugins/<id>/.identity.json` |
| Which Store entry a plugin came from | `fy_catalog_install.py` | `~/framey/plugins/<id>/.catalog.json` |
| Which tests on a real headset are on record | `fy_catalog_notes.py` | `catalog/frame-notes.json` |
| Your own fan profiles, and the one you chose | `modules/fan/backend.py` | `~/.config/frame-fan/fan-profiles.json` and `fan.json` |
| The fan profile that runs now | `modules/fan/fan-apply.py` | `/etc/frame-fan/fan/applied.json` |

A plugin's own settings are in `~/.config/framey/plugins/<id>/settings.json`. The plugin decides what is in them; `fy_store.py` reads and writes them safely.

You write three files yourself, and Framey only reads them: `loader.json`, `developer` and `safe`, all in `~/.config/framey/`.

**In memory only:** page tokens, open connections, the list of failed plugins and which page shows the window are held by `framey.py`. They are lost on a restart, on purpose.

**Private data.** Plugin settings and logs can hold anything the plugin put there. Nothing is sent anywhere unless you send a report. Diagnostics and reports hide known private paths, but read them before sharing.

## Which check to run

| You changed | Run |
|---|---|
| One Python file | `python3 -I -m unittest discover -s tests -p 'test_<name>*.py'` |
| A page script | `node tests/js/<name>.test.js` |
| How the window looks or moves | `npm run browser:test` |
| Plugin API or types | `npm run types:check` and `npm run python:types` |
| Fan Control | `python3 -I -m unittest discover -s modules/fan/tests -p 'test_*.py'` |
| The list of files in Framey | `python3 tools/pack_core.py --write-manifest`, then `python3 tools/maps.py --write` |
| Decky support | `python3 -I .github/ci/offline_assessment.py` |
| Anything, before you call it done | `npm run check`, then every test |

Set-up for these is in [docs/development.md](docs/development.md).
