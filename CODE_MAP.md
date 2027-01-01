# Code map

Where things live inside Framey, for people changing it. If you only want to call Framey from a plugin, read [API_MAP.md](API_MAP.md).

Every code file has one row here. `python3 tools/maps.py` says which rows are missing or gone. With `--write` it adds new files at the end, drops gone ones and refreshes the **Uses** column: which other files of Framey a file needs. The jobs are written by hand and kept.

Tests are not listed. They are in `tests/`, named after what they test. Nor are the small plugins behind the cards in "Make your own": they are in `starters/`, and `starters/index.json` says what each one shows. Framey reads all of them from `starters/cards.jsonl`, which `tools/pack_cards.py` makes.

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
| `framey.py` | Starts Framey, loads the other files, and updates or repairs Framey itself. | `fy_app_lock`, `fy_cdp`, `fy_core_layout`, `fy_fetch`, `fy_first_minute`, `fy_from_first`, `fy_frontend`, `fy_github`, `fy_give_back`, `fy_install`, `fy_names`, `fy_net`, `fy_rescue`, `fy_session`, `fy_setup`, `fy_startup`, `fy_surface`, `fy_unfinished_install`, `fy_updates` |
| `fy_names.py` | The list of which file owns each shared name, and what each file must have to count as whole. | - |
| `fy_core_layout.py` | Says which files make up a complete Framey, without running any of them. | - |
| `fy_startup.py` | Names every file of Framey that is missing or cannot load, starts the optional parts one by one, and ends them. | `fy_access`, `fy_admin`, `fy_admin_window`, `fy_config`, `fy_decky_runtime`, `fy_dev`, `fy_download`, `fy_early`, `fy_give_back`, `fy_inside`, `fy_panel`, `fy_plugins`, `fy_rescue`, `fy_rooms`, `fy_session`, `fy_surface` |
| `fy_give_back.py` | Keeps Framey small: it takes little memory at once, and what nobody uses any more goes back to Linux. | - |
| `fy_setup.py` | Unusual setups: plugins kept in another folder, and how much is written to the logs. | `fy_config` |
| `fy_config.py` | What you chose in the settings, and the files that only you can change. | `fy_access`, `fy_iso`, `fy_state` |
| `fy_switches.py` | The two switches a person may turn in the window: developer mode, and starting without plugins. | `fy_calls`, `fy_dev`, `fy_reopen` |
| `fy_remote.py` | Remote access (SSH): whether it is on, turning it on after a yes, and the news when something else turned it on. | `fy_platform`, `fy_store` |
| `fy_reopen.py` | Opens Framey's window again after a restart that somebody asked for in it, and once when Steam's pages went. | `fy_frontend`, `fy_overlay_browser`, `fy_panel_trouble`, `fy_platform`, `fy_plugins`, `fy_surface` |
| `fy_language.py` | Framey's own words in another language: which there are, which one is chosen, and its file. | `fy_config`, `fy_frontend`, `fy_state`, `fy_surface` |
| `fy_state.py` | Reads, checks, saves and repairs `settings.json`. | `fy_plugins` |
| `fy_plugin_names.py` | Gives an installed plugin a name of the person's own, or its maker's name back. | `fy_frontend`, `fy_state` |
| `fy_cdp.py` | The link to Steam's pages: lists them, opens one, and checks that the port belongs to this user. | - |
| `fy_session.py` | Looks after one Steam page: loads Framey into it, checks it is still there and passes on its requests. | `fy_access`, `fy_backends`, `fy_calls`, `fy_cdp`, `fy_config`, `fy_frontend`, `fy_iso`, `fy_jobs`, `fy_old_plugins`, `fy_panel_window`, `fy_plugins`, `fy_rescue`, `fy_startup`, `fy_steam_error`, `fy_surface`, `fy_way_in`, `fy_way_out` |
| `fy_frontend.py` | Puts together the scripts that Framey loads into Steam's pages. | `fy_access`, `fy_calls`, `fy_config`, `fy_decky_runtime`, `fy_language`, `fy_message_box`, `fy_old_plugins`, `fy_plugins`, `fy_session`, `fy_surface`, `fy_way_out` |
| `fy_access.py` | Decides who may ask what, by the secret token each request carries. | `fy_backends`, `fy_cdp`, `fy_config`, `fy_decky_runtime`, `fy_files`, `fy_old_plugins`, `fy_platform`, `fy_plugins`, `fy_rooms` |
| `fy_calls.py` | Sends each request to the file that answers it, and lets only one change run at a time. | `framey`, `fy_access`, `fy_admin_window`, `fy_backends`, `fy_browser`, `fy_catalog`, `fy_choose`, `fy_config`, `fy_decky_runtime`, `fy_dev`, `fy_diag`, `fy_doubt`, `fy_download`, `fy_early`, `fy_file_install`, `fy_files`, `fy_frontend`, `fy_guest`, `fy_headset`, `fy_home_ask`, `fy_inside`, `fy_inspector`, `fy_install`, `fy_jobs`, `fy_language`, `fy_logs`, `fy_maint`, `fy_media`, `fy_message_box`, `fy_net`, `fy_own`, `fy_panel`, `fy_picked`, `fy_pictures`, `fy_place`, `fy_plugin_names`, `fy_plugins`, `fy_receipts`, `fy_remote`, `fy_reopen`, `fy_report`, `fy_rescue`, `fy_rooms`, `fy_setup`, `fy_startup`, `fy_state`, `fy_steam`, `fy_steam_messages`, `fy_steam_news`, `fy_steam_places`, `fy_store`, `fy_surface`, `fy_switches`, `fy_targets`, `fy_try_build`, `fy_update_news`, `fy_updates`, `fy_version_back`, `fy_version_settings`, `fy_versions`, `fy_way_in`, `fy_way_out`, `fy_work` |
| `fy_platform.py` | The one place that knows what Framey expects from Steam, SteamVR and SteamOS. | - |

## When something is broken

| File | Job | Uses |
|---|---|---|
| `fy_rescue.py` | The repair card: says in Steam why Framey's window cannot open, and offers a way back, or takes it when the window has lost its first file. | `fy_calls`, `fy_doubt`, `fy_first_minute`, `fy_frontend`, `fy_steam_error`, `fy_surface` |
| `fy_doubt.py` | Notices that somebody presses Framey's icon again and again, and offers to start without plugins. | `fy_access`, `fy_calls`, `fy_config`, `fy_plugins`, `fy_steam_error`, `fy_surface`, `fy_switches` |
| `fy-rescue.js` | Draws that card. | loaded on its own |
| `fy_way_in.py` | Keeps one visible way to open Framey when a part of Steam it used is gone. | `fy_frontend`, `fy_panel`, `fy_platform`, `fy_surface` |
| `fy_way_out.py` | Notices that Steam's page breaks again and again once plugins run, and starts without them. | `fy_access`, `fy_calls`, `fy_config`, `fy_frontend`, `fy_platform`, `fy_plugins`, `fy_rooms`, `fy_store`, `fy_surface`, `fy_switches` |
| `fy_early.py` | Starts the programs of plugins with the headset, brings back those that had to end, and says how that stands. | `fy_access`, `fy_backends`, `fy_config`, `fy_decky_runtime`, `fy_plugins`, `fy_state`, `fy_store`, `fy_way_out` |
| `fy_steam_error.py` | Notices that Steam shows an error of its own while plugins have code in that page, and offers a way out. | `fy_access`, `fy_calls`, `fy_card_search`, `fy_card_update`, `fy_config`, `fy_doubt`, `fy_platform`, `fy_plugins`, `fy_store`, `fy_surface`, `fy_way_out` |
| `fy_card_search.py` | Finds out which plugin makes Steam show an error, by turning them off and on again one after another. | `fy_calls`, `fy_config`, `fy_plugins`, `fy_store` |
| `fy_card_update.py` | Lets the card about an error in Steam mend the plugin it names, by that plugin's ordinary update. | `fy_access`, `fy_backends`, `fy_calls`, `fy_catalog`, `fy_config`, `fy_install`, `fy_plugins`, `fy_store`, `fy_update_base`, `fy_update_batch`, `fy_update_news`, `fy_update_sources`, `fy_update_words` |
| `fy_unfinished_install.py` | Finishes at the next start what a power cut left half done. | `fy_surface` |
| `fy_app_lock.py` | The lock that the Framey App holds while it changes files here, so the two never do it at once. Framey works without this part, but then deletes no older copy. | - |
| `fy_from_first.py` | The released Framey 1.0.1, for people who want back what they had before the new Framey. | - |
| `fy_first_minute.py` | Puts Framey 1.0.1 back if a new Framey that came with the released App never lasts a minute, and keeps the pages that say that an older version is back. | `fy_frontend`, `fy_old_service` |
| `fy_old_service.py` | Where the released Framey App still wrote the service file: asks systemd for more memory, and that Framey goes on when Linux ends one program of a plugin. Until the next reboot, never on the disk. | - |

## The window's place

| File | Job | Uses |
|---|---|---|
| `fy_panel.py` | Decides where Framey's window goes and moves it. | `fy_config`, `fy_frontend`, `fy_overlay`, `fy_overlay_browser`, `fy_panel_trouble`, `fy_panel_window`, `fy_platform`, `fy_reopen`, `fy_surface` |
| `fy_panel_window.py` | Owns Framey's one separate window: makes it, talks to its halves in Steam and SteamVR, and puts it away. | `fy_overlay`, `fy_overlay_browser`, `fy_overlay_helper` |
| `fy_panel_trouble.py` | Decides when to stop trying the separate window and open inside Steam instead, and says why. | `fy_platform` |
| `fy_surface.py` | Knows which window shows Framey now, and sends it messages. Tells an open one when somebody turns a plugin on or off. | `fy_access`, `fy_cdp`, `fy_config`, `fy_frontend`, `fy_guest`, `fy_old_plugins`, `fy_panel`, `fy_plugins`, `fy_reopen`, `fy_rescue`, `fy_session`, `fy_steam_error`, `fy_unfinished_install`, `fy_way_out` |
| `fy_overlay.py` | The SteamVR calls for Framey's own window. | `fy_platform` |
| `fy_overlay_helper.py` | Runs those calls in a small process of its own, so a SteamVR crash cannot take Framey down. | `fy_overlay` |
| `fy_overlay_browser.py` | Opens, shows, hides and closes the browser page behind that window. | `fy_cdp`, `fy_platform` |
| `fy_iso.py` | Can run Framey's page scripts apart from Steam's. Off unless you turn it on. | - |

## Plugins and their backends

A backend is a plugin's optional Python part. Each one runs in a process of its own, called a worker.

| File | Job | Uses |
|---|---|---|
| `fy_plugins.py` | Reads the plugins folder: each plugin's description, source, version and data folders. | `fy_config`, `fy_old_plugins`, `fy_pkg`, `fy_receipts`, `fy_state`, `fy_store`, `fy_version_settings` |
| `fy_old_plugins.py` | Plugins made for Framey 1.0: says which ones they are, and what 1.0 gave their page and their backend. | `fy_plugins`, `fy_surface` |
| `fy_backends.py` | The front door to the workers for the rest of Framey: start, call, check and stop. | `fy_access`, `fy_admin`, `fy_calls`, `fy_config`, `fy_decky_runtime`, `fy_early`, `fy_frontend`, `fy_pkg`, `fy_plugins`, `fy_rooms`, `fy_startup`, `fy_store`, `fy_supervisor`, `fy_surface` |
| `fy_admin.py` | Framey's side of plugins with administrator rights: gives them, takes them back, and brings both sides in line at the start. | `fy_admin_entry`, `fy_admin_settings`, `fy_admin_wish`, `fy_backends`, `fy_catalog_feed`, `fy_catalog_format`, `fy_config`, `fy_pkg`, `fy_receipts`, `fy_store`, `fy_update_base`, `fy_update_words` |
| `fy_admin_entry.py` | What an entry on Framey's list says about a plugin's part with administrator rights. | - |
| `fy_admin_wish.py` | How the person left the switch "Administrator rights" of each plugin. | `fy_plugins`, `fy_store` |
| `fy_admin_line.py` | Passes on what Framey and a helper with administrator rights say to each other. | `fy_admin_settings` |
| `fy_admin_settings.py` | Carries a plugin's settings and files between Framey and a helper with administrator rights. | - |
| `fy_admin_window.py` | The switch "Administrator rights" on a plugin's card, also while it waits for the Framey App. | `fy_admin`, `fy_admin_entry`, `fy_admin_wish`, `fy_catalog_format`, `fy_config`, `fy_plugins`, `fy_update_base`, `fy_update_words` |
| `fy_supervisor.py` | Looks after all workers: starts and stops them, queues calls and notices crashes. | `fy_backend_events`, `fy_backend_farewell`, `fy_backend_places`, `fy_backend_process`, `fy_backend_ready`, `fy_backend_record`, `fy_backend_requests`, `fy_backend_room`, `fy_backend_rules`, `fy_backend_run`, `fy_backend_split`, `fy_backend_start`, `fy_backend_talk`, `fy_config`, `fy_headset`, `fy_old_backends`, `fy_plugins`, `fy_proto`, `fy_store` |
| `fy_work.py` | Functions of a plugin's Python that its page runs by name, for as long as they take: `api.run` and `api.jobs`. | `fy_backends`, `fy_progress`, `fy_proto` |
| `fy_backend_farewell.py` | Lets a plugin clean up after itself when it is uninstalled. | `fy_backend_rules` |
| `fy_backend_start.py` | Brings one backend up, and first updates its saved settings when its version changed. | `fy_backend_rules`, `fy_config`, `fy_plugins`, `fy_store` |
| `fy_backend_process.py` | Starts and ends the worker process itself, and keeps what it printed when it failed. | `fy_backend_kin`, `fy_proto` |
| `fy_backend_places.py` | Decides which backend may start, which one waits for a place, and which one rests to make room for it. | `fy_backend_pack`, `fy_backend_room`, `fy_backend_rules`, `fy_config` |
| `fy_backend_room.py` | Decides whether one more backend fits in memory, and explains it when none does. | `fy_backend_memory`, `fy_backend_programs`, `fy_backend_rules` |
| `fy_backend_memory.py` | Measures how much memory each backend really uses and shares what is left. | `fy_backend_kin` |
| `fy_backend_programs.py` | Watches the programs that Framey fetched for plugins, so that one never takes the memory Framey itself needs. | `fy_backend_kin`, `fy_backend_memory` |
| `fy_backend_kin.py` | Finds out which programs a plugin started, by who started whom. | - |
| `fy_backend_rules.py` | What a plugin may ask for its backend, such as time and memory, and the most it can get. | `fy_old_plugins` |
| `fy_backend_split.py` | Splits the programs of plugins off from one that is ready, so that they share what Python and Framey's own part take. | `fy_proto` |
| `fy_backend_talk.py` | What Framey and the backend of one plugin say to each other: a message out, its answer in, and what it says by itself. | `fy_backend_process`, `fy_backend_rules`, `fy_proto` |
| `fy_backend_run.py` | Functions of a plugin's Python that its page runs by name, for as long as they take: here in Framey's own process. | `fy_backend_rules` |
| `fy_backend_record.py` | What the supervisor knows about one plugin backend: its process, its calls and why it stopped. | - |
| `fy_old_backends.py` | Backends of plugins made for Framey 1.0: starts them with Framey, keeps them running, takes their large answers. | `fy_backend_room`, `fy_backend_rules`, `fy_calls` |
| `fy_backend_ready.py` | The one program that plugins' programs are split off from. | `fy_old_plugins` |
| `fy_backend_pack.py` | Lets quiet programs of plugins pack the memory that they do not use, so that another one fits beside them. | - |
| `fy_old_worker.py` | The ready program that the backends of all plugins are split off from, and what Framey 1.0 gave a backend made for it. | `fy_old_plugins`, `fy_proto`, `fy_worker` |
| `fy_backend_events.py` | The queue of messages from backends to their pages. | `fy_proto` |
| `fy_backend_requests.py` | Answers what a backend asks Framey for: downloads, files, media links and the log. | `fy_backend_rules`, `fy_proto` |
| `fy_worker.py` | The program inside a worker: loads one `backend.py` and runs its calls. | `fy_proto` |
| `fy_worker_run.py` | In a plugin's own process: the functions of its backend.py that its page runs by name, for as long as they take. | `fy_proto` |
| `fy_proto.py` | The one-line JSON messages between Framey and a worker. | - |
| `fy_sdk.py` | Builds the `framey_api` module that a backend imports. | `fy_store` |
| `fy_store.py` | Each plugin's folders, saved settings, log and copies of old settings. | - |
| `fy_files.py` | Lists folders for the file picker, only inside the folders that are allowed. | `fy_config`, `fy_picked`, `fy_store` |
| `fy_reach.py` | What a file or folder that a person picks for a plugin may be, and the way to it on the disk. | - |
| `fy_picked.py` | Remembers which files and folders a person picked for a plugin, and lets it reach those and nothing else. | `fy_files`, `fy_plugins`, `fy_reach`, `fy_store` |
| `fy_choose.py` | A plugin asks the person for a file or a folder, and Framey's window lets them look for it. | `fy_access`, `fy_file_install`, `fy_panel`, `fy_picked`, `fy_plugins`, `fy_reach`, `fy_surface` |
| `fy_media.py` | Turns a plugin's file into a link that its page can show. | `fy_files`, `fy_proto` |
| `fy_image.py` | Says whether some bytes are a small, plain picture. | - |
| `fy_pictures.py` | Finds the picture of a plugin: its own icon, or the one a Store shows for it. | `fy_catalog`, `fy_catalog_feed`, `fy_catalog_format`, `fy_decky_runtime`, `fy_files`, `fy_image`, `fy_media`, `fy_net`, `fy_plugins` |
| `fy_net.py` | Downloads for plugins, with limits on address, size and time. | `fy_config`, `fy_download`, `fy_files`, `fy_home_fetch`, `fy_pieces` |
| `fy_large.py` | What the two ways for large downloads share: how a plugin's request is read, and which addresses it may use. | `fy_access`, `fy_net`, `fy_plugins` |
| `fy_turns.py` | Who may download next, so that no plugin keeps the others waiting. | - |
| `fy_pieces.py` | An answer from the internet for a plugin's page, of any size, in pieces that the page asks for. | `fy_access`, `fy_large`, `fy_net`, `fy_turns` |
| `fy_download.py` | A download of any size straight to the disk, for a plugin. | `fy_access`, `fy_files`, `fy_frontend`, `fy_large`, `fy_net`, `fy_plugins`, `fy_progress`, `fy_surface`, `fy_turns` |
| `fy_progress.py` | News of what goes on for a while, a download or a function of a plugin: for whoever waits for it, and for the person. | `fy_frontend`, `fy_surface` |
| `fy_home_net.py` | What the system knows about the home network: which addresses are the headset's own, where the routers are, and by which hardware number and saved connection a device can be known again. | - |
| `fy_home_search.py` | Asks the home network once which devices are there. | `fy_home_net` |
| `fy_devices.py` | Remembers which device at home a person lets one plugin use, and checks at each request that it is still that device, in that network. | `fy_home_net`, `fy_net`, `fy_store` |
| `fy_home_ask.py` | What a plugin's plugin.json asks for at home, and the question to the person about it. | `fy_access`, `fy_devices`, `fy_home_net`, `fy_home_search`, `fy_plugins` |
| `fy_home_fetch.py` | Takes a plugin's request to the one device at home that the person let it use. | `fy_devices`, `fy_home_ask`, `fy_home_net`, `fy_net`, `fy_plugins` |
| `fy_browser.py` | Opens a web link for a plugin. | `fy_access`, `fy_links`, `fy_net`, `fy_platform`, `fy_plugins` |
| `fy_targets.py` | Adds a plugin's styles and scripts to Steam's pages, and puts them back after a reload. | `fy_config`, `fy_surface` |
| `fy_steam.py` | Decides who may ask about Steam's games, and how often. | `fy_access`, `fy_platform`, `fy_steam_data`, `fy_steam_transport` |
| `fy_rooms.py` | The front door to plugins inside Steam's page, for both kinds: who waits for an answer, whose room opens, and who leaves before a program ends. | `fy_access`, `fy_decky_runtime`, `fy_plugins`, `fy_receipts`, `fy_surface` |
| `fy_steam_data.py` | The few fixed questions about Steam's games, and checks on the answers. | `fy_platform` |
| `fy_steam_transport.py` | The connection used to ask Steam those questions. | `fy_cdp`, `fy_steam_data` |
| `fy_steam_page.py` | Asks Steam's shared page for one thing on behalf of a plugin. | `fy_cdp`, `fy_platform` |
| `fy_steam_places.py` | Opens a named place in Steam for a plugin: a game, the store, the library, downloads, settings. | `fy_access`, `fy_panel`, `fy_platform`, `fy_steam_page` |
| `fy_links.py` | Opens a web page in Steam's own window, because SteamOS comes without a browser. | `fy_platform`, `fy_steam_page`, `fy_steam_places` |
| `fy_steam_messages.py` | Shows a plugin's message as one of Steam's own, so it is seen while Framey is closed. | `fy_access`, `fy_config`, `fy_message_box`, `fy_pictures`, `fy_platform`, `fy_plugins`, `fy_steam_page` |
| `fy_message_box.py` | Remembers what plugins said through Steam: what a press leads to, and what goes back into Steam's list after a restart. | `fy_access`, `fy_backends`, `fy_plugins`, `fy_steam_messages`, `fy_steam_page`, `fy_steam_places`, `fy_store`, `fy_surface` |
| `fy_steam_news.py` | Tells plugins what Steam loads and which games run, as soon as it changes. | `fy_cdp`, `fy_platform`, `fy_progress`, `fy_steam_data`, `fy_steam_page` |
| `fy_headset.py` | Tells plugins when the headset goes to sleep and wakes up, comes on or off the charger, or has a network. | `fy_headset_ear`, `fy_plugins`, `fy_surface`, `fy_system_bus` |
| `fy_headset_ear.py` | Hears from the system itself when the headset goes to sleep and wakes up, comes on or off the charger, and has a network. | `fy_system_bus` |
| `fy_system_bus.py` | One connection to the bus on which the system's own services talk (D-Bus): reads their news, changes nothing. | - |

## The Store and installing

| File | Job | Uses |
|---|---|---|
| `fy_catalog.py` | Answers the Store page: the list, one plugin's details, and the start of an install. | `fy_catalog_compat`, `fy_catalog_feed`, `fy_catalog_format`, `fy_catalog_install`, `fy_catalog_job`, `fy_catalog_notes`, `fy_decky_runtime`, `fy_github`, `fy_pkg`, `fy_plugins`, `fy_receipts`, `fy_version_back` |
| `fy_catalog_feed.py` | Downloads the Store's list, keeps the last good copy and waits when a server asks for it. | `fy_catalog_format`, `fy_config`, `fy_net`, `fy_pkg`, `fy_receipts`, `fy_search`, `fy_store` |
| `fy_search.py` | The search that forgives, for lists the service sorts out. | - |
| `fy_catalog_format.py` | Reads a Store list and refuses anything in it that is not as it should be. | `fy_admin_entry`, `fy_net`, `fy_pkg`, `fy_receipts` |
| `fy_receipts.py` | Reads what stands beside an installed plugin about the Store it came from, and the rules for such a source. | `fy_admin_entry`, `fy_catalog_format`, `fy_store` |
| `fy_catalog_compat.py` | Says in plain words whether a listed plugin suits this Framey and this headset. | `fy_pkg`, `fy_plugins` |
| `fy_catalog_notes.py` | Tells which plugins somebody really tested on a Steam Frame, and how each listed version was looked at. | `fy_catalog_format`, `fy_pkg` |
| `fy_catalog_install.py` | Installs one plugin from the Store, or puts everything back the way it was. | `fy_admin`, `fy_backends`, `fy_catalog_compat`, `fy_catalog_feed`, `fy_catalog_format`, `fy_hold`, `fy_install`, `fy_pkg`, `fy_receipts`, `fy_store`, `fy_update_keep`, `fy_update_words` |
| `fy_catalog_versions.py` | The older versions of a plugin on Framey's own list or on somebody's own one. | `fy_catalog`, `fy_catalog_format`, `fy_catalog_install`, `fy_hold`, `fy_pkg` |
| `fy_file_install.py` | Installs a plugin from a ZIP on the headset or behind a web link: says what is inside, and puts it in place. | `fy_catalog`, `fy_catalog_feed`, `fy_catalog_install`, `fy_decky_runtime`, `fy_files`, `fy_hold`, `fy_install`, `fy_link_file`, `fy_pkg`, `fy_plugins`, `fy_receipts`, `fy_update_base`, `fy_update_keep`, `fy_version_back` |
| `fy_link_file.py` | Fetches the ZIP behind a web link, and holds it while a person looks at what is inside. | `fy_catalog_format`, `fy_catalog_install`, `fy_fetch`, `fy_github`, `fy_net`, `fy_plugins` |
| `fy_catalog_job.py` | Follows a running install: how far it is, and stopping it while that is still safe. | `fy_calls`, `fy_catalog_format`, `fy_pkg` |
| `fy_install.py` | Puts plugin folders in place, swaps, restores and removes them, so that a power cut breaks nothing. | `fy_admin`, `fy_admin_window`, `fy_backends`, `fy_config`, `fy_devices`, `fy_home_ask`, `fy_message_box`, `fy_net`, `fy_picked`, `fy_pictures`, `fy_pkg`, `fy_plugins`, `fy_rooms`, `fy_store`, `fy_version_settings` |
| `fy_pkg.py` | The rules for `plugin.json`, version numbers, ZIP files and helper programs. | - |
| `fy_fetch.py` | Downloads one file, with a time limit for the whole of it. | `fy_net` |
| `fy_github.py` | The questions Framey asks GitHub, and which projects their makers closed. | `fy_maint` |
| `fy_maint.py` | Asks GitHub whether a plugin's project is still looked after. | `fy_jobs`, `fy_plugins` |

## Updates

| File | Job | Uses |
|---|---|---|
| `fy_jobs.py` | The update buttons on a plugin: check, update, keep this version, try again, go back. | `fy_admin`, `fy_backends`, `fy_frontend`, `fy_github`, `fy_install`, `fy_maint`, `fy_plugins`, `fy_protected`, `fy_surface`, `fy_update_words`, `fy_version_back` |
| `fy_updates.py` | The front door to the files below. If one of them is missing, only its part stops. | `fy_config`, `fy_jobs`, `fy_surface`, `fy_update_base`, `fy_update_check`, `fy_update_record`, `fy_update_words` |
| `fy_update_check.py` | Finds which versions exist, and which of them you may choose. | `fy_github`, `fy_plugins`, `fy_update_base`, `fy_update_words` |
| `fy_update_apply.py` | Puts a chosen version in place, and brings the old one back when that fails. | `fy_backends`, `fy_github`, `fy_hold`, `fy_install`, `fy_plugins`, `fy_update_base`, `fy_update_keep`, `fy_update_words` |
| `fy_update_keep.py` | Keeps a plugin's one earlier copy safe meanwhile. | `fy_install`, `fy_receipts`, `fy_update_words`, `fy_version_settings` |
| `fy_version_back.py` | Going back to the version kept from the last update, and forward again. | `fy_admin`, `fy_backends`, `fy_config`, `fy_hold`, `fy_install`, `fy_pkg`, `fy_plugins`, `fy_receipts`, `fy_update_words`, `fy_version_settings` |
| `fy_version_settings.py` | What becomes of a plugin's settings when its version changes, back and forward. | `fy_admin`, `fy_backends`, `fy_config`, `fy_hold`, `fy_install`, `fy_pkg`, `fy_receipts`, `fy_store`, `fy_update_words` |
| `fy_versions.py` | Every version of a plugin: which there are, and putting one in place. | `fy_catalog`, `fy_catalog_versions`, `fy_frontend`, `fy_hold`, `fy_pkg`, `fy_plugins`, `fy_receipts`, `fy_update_base`, `fy_update_words`, `fy_version_back` |
| `fy_hold.py` | A plugin that stays on its version, because the person froze it or went back to it on purpose. | `fy_config`, `fy_state` |
| `fy_update_batch.py` | Update all: plans it, then updates one plugin after another. | `fy_config`, `fy_github`, `fy_hold`, `fy_install`, `fy_plugins`, `fy_surface`, `fy_update_base`, `fy_update_sources`, `fy_update_words` |
| `fy_update_sources.py` | Brings one plugin that came from a Store, Framey's own or Decky's, to its newest version. | `fy_catalog`, `fy_receipts`, `fy_update_words` |
| `fy_update_auto.py` | Decides when the daily check is due, and runs it. | `fy_config`, `fy_give_back`, `fy_jobs`, `fy_plugins`, `fy_update_base`, `fy_update_news`, `fy_update_record`, `fy_update_words` |
| `fy_update_record.py` | Remembers what the last check found, for the dot on the icon and the messages. | `fy_config`, `fy_decky_runtime`, `fy_plugins`, `fy_receipts`, `fy_surface`, `fy_update_base` |
| `fy_update_news.py` | What the window shows about updates without looking for any: the names behind the dot. | `fy_catalog`, `fy_plugins`, `fy_receipts` |
| `fy_update_companion.py` | Downloads the extra program that a plugin says it needs, after checking it is the right one. | `fy_pkg`, `fy_plugins`, `fy_update_base`, `fy_update_check`, `fy_update_words` |
| `fy_try_build.py` | Tries one build of Framey that is still being looked at: a pull request, by its number or link. | `fy_config`, `fy_github`, `fy_update_base`, `fy_update_words` |
| `fy_update_words.py` | Says in plain English what went wrong with an update. | - |
| `fy_update_base.py` | What the update files share: errors, version rules and progress. | `fy_calls`, `fy_config`, `fy_hold`, `fy_install`, `fy_pkg`, `fy_plugins`, `fy_surface`, `fy_update_words` |
| `fy_protected.py` | Updates for a plugin with a signed administrator part, such as Fan Control. | `fy_backends`, `fy_config`, `fy_github`, `fy_install`, `fy_jobs`, `fy_plugins`, `fy_update_base`, `fy_update_keep`, `fy_update_words` |

## Reports and tools for makers

| File | Job | Uses |
|---|---|---|
| `fy_report.py` | Writes a draft of a problem report. Sends nothing by itself. | `fy_links`, `fy_platform`, `fy_redact`, `fy_test_report` |
| `fy_test_report.py` | A report about how a plugin did: the form of a test report from the guide, with the tedious part filled in. | `fy_access`, `fy_admin_window`, `fy_config`, `fy_decky_runtime`, `fy_frontend`, `fy_platform`, `fy_plugins`, `fy_receipts`, `fy_redact`, `fy_redact_words`, `fy_report` |
| `fy_redact.py` | Hides private details in text before anyone sees it. | `fy_redact_words` |
| `fy_redact_words.py` | Finds private words in ordinary sentences, such as "password is ...". | - |
| `fy_diag.py` | A snapshot of how Framey is doing, for developer mode. | `fy_config`, `fy_platform`, `fy_plugins`, `fy_redact`, `fy_surface` |
| `fy_logs.py` | What Framey and its plugins wrote down, for the Log page: the end of each log, without private things. | `fy_frontend`, `fy_plugins`, `fy_redact` |
| `fy_dev.py` | Reloads a plugin when its files change, and lists Steam's pages. For developer mode. | `fy_calls`, `fy_config`, `fy_install`, `fy_platform` |
| `fy_inside.py` | For makers: the switches that look inside Steam's pages. Valve's own menus, React's parts in the console, and React's own tools. | `fy_cdp`, `fy_config`, `fy_frontend`, `fy_platform`, `fy_react_tools`, `fy_steam_page` |
| `fy_inspector.py` | For makers: Steam's pages in the inspector of a browser on another computer, behind a switch and a key. | `fy_cdp`, `fy_config`, `fy_frontend`, `fy_home_net`, `fy_platform`, `fy_steam_page`, `fy_surface` |
| `fy_react_tools.py` | For makers: connects React's own tools, a program on their computer, to Steam's page. | `fy_cdp`, `fy_frontend`, `fy_platform`, `fy_steam_page`, `fy_way_out` |
| `fy_guest.py` | One plugin that runs for real, but beside the installed ones: a card that is being tried, or somebody's own plugin in the test room. | `fy_access`, `fy_backends`, `fy_calls`, `fy_config`, `fy_dev`, `fy_frontend`, `fy_install`, `fy_plugins`, `fy_session`, `fy_starters`, `fy_startup`, `fy_surface` |
| `fy_own.py` | One's own plugins, from the first press to "It's ready". | `fy_backends`, `fy_config`, `fy_guest`, `fy_install`, `fy_logs`, `fy_plugins`, `fy_report`, `fy_starters`, `fy_surface` |
| `fy_place.py` | Where in a plugin's own files something went wrong: the file's name and the line. | - |
| `fy_starters.py` | The cards that show what a plugin can do, and the plugin folder that is made from one. | - |

## Page scripts

These run inside Steam's browser pages. "Panel" scripts are joined into one and loaded in the order that `PANEL_JS` in `fy_frontend.py` gives.

| File | Job | Uses |
|---|---|---|
| `bar.js` | The Framey icon on Steam's bottom bar. | loaded on its own |
| `fy-badge.js` | The update dot on that icon. | loaded on its own |
| `inject.js` | Starts Framey in the page: the one safe line to the service, and small tools the others share. | panel |
| `fy-registry.js` | Gives each plugin its own handle, tells other pages when a page has come, and takes everything back when the plugin goes. | panel |
| `fy-old-plugins.js` | Plugins made for Framey 1.0: gives their page the one `Framey` object they know, which is window.Framey itself. | panel |
| `fy-shell.js` | The window's frame, and the way from one page to the next. | panel |
| `fy-launcher.js` | The strip of tiles above Steam's bar. | panel |
| `fy-home.js` | The three tabs, Plugins, Store and Settings, and where you were. Keeps an open screen about plugins true. | panel |
| `fy-home-kit.js` | The look of the window: rows, buttons, and how one screen follows another. | panel |
| `fy-home-plugins.js` | The Plugins tab: the list, and everything you can do to one plugin. | panel |
| `fy-home-rename.js` | The page where a person gives a plugin a name of their own, or its maker's name back. | loaded on its own |
| `fy-home-versions.js` | Every version of a plugin: the list, and one of them with its day, its news and its button. | loaded on its own |
| `fy-home-background.js` | The switch "Works in the background" of a plugin that starts with the headset. | panel |
| `fy-home-verdict.js` | "How did it go?": a person says whether a plugin works, reads the finished report and sends it, or does not. | loaded on its own |
| `fy-home-store.js` | The Store tab: finding a plugin, seeing whether it suits this headset, and adding it. | panel |
| `fy-home-file.js` | Adding a plugin that is not in the Store, from a ZIP on the headset or from a web link: choosing it, seeing what is inside, and one press to install. | panel |
| `fy-home-remote.js` | Remote access in the window: whether it is on, turning it on after a question, and the news when something else did. | panel |
| `fy-home-rights.js` | The switch "Administrator rights" with its orange warning: on the card, in the Store and above the plugin's own page. | panel |
| `fy-home-back.js` | What a plugin's own page and its dots offer to undo: "Go back", taking updates again, and putting the same version back clean. | panel |
| `fy-news.js` | News about updates in the window. | panel |
| `fy-home-settings.js` | The Settings tab: updates, Decky plugins, advanced pages and help. | panel |
| `fy-home-logs.js` | The logs of Framey and of each plugin, newest first, with mistakes in red and a button to copy them. | loaded on its own |
| `fy-language.js` | The page to choose the language of Framey's own words. Framey brings it into the window when it is opened. | loaded on its own |
| `fy-said.js` | What Framey writes where it is used, in the chosen language: the Store, the frame around a page, what stands in the controls for plugins, and what the service says. | loaded on its own |
| `fy-guest.js` | The one plugin that is being tried, on the window's side: a card, or somebody's own plugin in the test room. | panel |
| `fy-home-dev.js` | "Make your own": the line at the bottom of Framey's window, and the pages behind it, where anybody can try what a plugin can do and read the code that does it. | panel |
| `fy-home-own.js` | One's own plugins in Framey's window: give one a name, see it run in the test room, find its files and its mistakes, and move it to the others when it is ready. | panel |
| `fy-home-devices.js` | Devices at home in Framey's window: the list of what is there, the number pad, the question before a plugin may use one, and taking it back. | panel |
| `fy-fit.js` | The words on a plugin's card about whether it suits this headset. | panel |
| `fy-api.js` | The `api` object that each plugin gets. | panel |
| `fy-notes.js` | The messages that Framey shows in its window: its own, and those of plugins through api.notify. | panel |
| `fy-work.js` | What goes on for a while in Framey's window: the one line on a plugin's page for its downloads and its functions, with Stop, and "Working" beside its name in the list. | loaded on its own |
| `fy-download.js` | Large downloads in Framey's window: api.download and api.stream for a plugin's page, and the question before a really large file. | loaded on its own |
| `fy-steam-asks.js` | What a plugin's page can ask of Steam: open a named place, right after the person's own press on that plugin. | panel |
| `fy-steam-news.js` | What a plugin hears of Steam: its downloads, and the games that run. | panel |
| `fy-headset.js` | What a plugin hears of the headset itself: it goes to sleep, wakes up, comes on or off the charger, has a network. | panel |
| `fy-ui.js` | Buttons, switches, sliders and lists for plugins. Fetches the files of the newer controls when one is used. | panel |
| `fy-ui-base.js` | What the newer controls share: their options, how one is drawn, and what is said when it is used wrongly. | - |
| `fy-ui-layer.js` | The screen a control opens on top of a page: title, Back, room, arrows for more pages. | - |
| `fy-ui-choose.js` | Controls to choose with: the dropdown, the check box and tabs. | - |
| `fy-ui-text.js` | A field to type in: one line, several lines, a number or a password. | - |
| `fy-ui-ask.js` | A question on top of a page, answered with yes or no. | - |
| `fy-ui-show.js` | Controls that only show something: progress, spinner and a label with a value. | - |
| `fy-ui-order.js` | A list that can be put in another order, on a screen of its own, with small buttons of the plugin in its rows. | - |
| `fy-ui-color.js` | A colour, chosen from a set or mixed. | - |
| `fy-ui-menu.js` | A short list of things to do, at the button or row that was pressed. | - |
| `fy-ui-sections.js` | A page with a list of names on its left and the open one's content beside it. | - |
| `fy-ui-look.js` | A picture that may take its time, a row of pictures to pick from, and an area that scrolls. | - |
| `fy-ui-rows.js` | What a page is laid out with: a row, a titled part, a name that moves, and the line of hints. | - |
| `fy-ui-screen.js` | A screen of the plugin's own on top of its page. | - |
| `fy-ui-slide.js` | What a slider can have beside its rail: marks, the way back to its usual value, and typing a number. | - |
| `fy-pictures.js` | Draws a plugin's tile: a shape and a letter, covered by its picture once the service has sent one. | panel |
| `fy-pages.js` | Extra pages, full-screen pages and overlays made by plugins. Left out in safe mode. | panel |
| `fy-picker.js` | The file and folder chooser. | panel |
| `fy-page-kit.js` | What the detailed pages are made of: buttons, screens, questions and progress. | panel |
| `fy-move.js` | Where the ring goes next, for every window, page and question of Framey, by where the controls are on the screen. | panel |
| `fy-stick.js` | While the stick or the keys are used: the line of hints, and the ring's way back after a page was drawn anew. | loaded on its own |
| `fy-window-kit.js` | How the detailed pages look in the window: rows, and pages by measured height instead of scrolling. | panel |
| `fy-page-results.js` | Shows what the last update did, until the person has seen it. | panel |
| `fy-versions.js` | The list of versions of a plugin or of Framey: read the notes, install one, go back. | panel |
| `fy-upstream.js` | Shows whether a plugin's project is still looked after. | panel |
| `fy-plugin-actions.js` | Everything that changes an installed plugin: update, repair, go back, remove. | panel |
| `fy-plugins-window.js` | The detailed plugin tools as they look in the window. | panel |
| `fy-modules.js` | The detailed plugin tools: versions, order, repair, install from a link. | panel |
| `fy-settings-updates.js` | Framey's own updates: check, install, go back a version. | panel |
| `fy-settings-decky.js` | Turns the Decky support package on or off, or removes it. | panel |
| `fy-settings-panel.js` | The Panel status screen: how the window is being shown, and what Framey missed in Steam. | panel |
| `fy-settings-window.js` | The detailed settings pages as they look in the window. | panel |
| `fy-settings.js` | The detailed settings pages. | panel |
| `fy-store-data.js` | What a store lists, which filters are set, and the requests behind them. Draws nothing. | panel |
| `fy-choose.js` | The page on which a person chooses a file or folder for a plugin. | loaded on its own |
| `fy-search.js` | The search that forgives, for the lists the window sorts out. | loaded on its own |
| `fy-store-job.js` | Follows one install, import or check until the person knows how it ended, and can cancel it. | panel |
| `fy-store-view.js` | Which screen of a store is open, what is on it and what its buttons do. | panel |
| `fy-store-panel.js` | Draws a store in Steam's own panel, one small step at a time. | panel |
| `fy-store-window.js` | Draws a store in the Framey window. | panel |
| `fy-decky-store.js` | Opens the Decky Store, also straight on one plugin: checks that Decky support is on, then hands the page to it. | panel |
| `fy-catalog.js` | What is special about Framey's own plugins on the full Store page. | panel |
| `fy-report.js` | The problem report page. | panel |
| `fy-dev-window.js` | The Developer page as it looks in the window. Loaded only in developer mode, before `fy-dev.js`. | loaded on its own |
| `fy-try-build.js` | Developer tools > Try a build: asks for a number or link, shows the warning and the exact commit, then asks for that build. Loaded only in developer mode. | loaded on its own |
| `fy-inside.js` | For makers: Valve's own menus, and React's parts from the console. | loaded on its own |
| `fy-react-tools.js` | For makers: holds React's own tools in Steam's page. | loaded on its own |
| `fy-dev.js` | The Developer page. Loaded only in developer mode. | loaded on its own |
| `fy-optional.js` | Loads the page half of Decky support, and unloads it when it changes. | panel |
| `fy-strings-en.js` | English words of the window: the first screens and the detailed pages. | panel |
| `fy-words-home.js` | English words of the pages in Framey's own window. | panel |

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

## Plugins with administrator rights

Part of Framey, and nothing else needs it: without it, such plugins run without their rights. The Framey App does not install it yet. It lies outside your home folder, belongs to the administrator, and keeps its own checked copy of each such plugin. A plugin with the switch on runs as administrator without a fence, as in Decky Loader. These parts were not attacked on purpose. `modules/administrator/tests/box.py` is the pretend headset that its tests run in; `ADMIN_BOX=1` switches them on.

| File | Job | Uses |
| --- | --- | --- |
| `modules/administrator/asked.py` | What may be asked at the door: one line of JSON, and nothing in it names a file, an address or a command. | - |
| `modules/administrator/door.py` | The administrator's part itself: answers one request at the door, then ends. | `fy_admin_entry` |
| `modules/administrator/fetch.py` | Fetches a plugin that needs administrator rights, in an account of its own without any right. | `fy_admin_entry`, `fy_catalog`, `fy_catalog_format`, `fy_net`, `fy_pkg`, `fy_receipts` |
| `modules/administrator/launch.py` | Starts one plugin's helper from the checked package. | `fy_admin_settings`, `fy_pkg`, `fy_worker` |
| `modules/administrator/place.py` | Puts the administrator's part into its folder and opens its door. | - |
| `modules/administrator/service.py` | A plugin's own service of SteamOS: put in place, started, stopped and taken away as its maker wrote it. | `fy_admin_entry`, `fy_pkg` |
| `modules/administrator/shelf.py` | The checked files of each plugin, as the administrator's part keeps them. | - |
| `modules/administrator/units.py` | How SteamOS starts each part and each plugin's helper: the text of the unit files. | - |

## Optional Decky support

Off by default and downloaded when you turn it on. Only the five `fy_decky_*.py` files belong to Framey itself; the rest is that download.

| File | Job | Uses |
|---|---|---|
| `fy_decky_runtime.py` | The front door: downloads, checks and loads Decky support, and answers its requests. | `fy_access`, `fy_backends`, `fy_config`, `fy_decky_manager`, `fy_decky_package`, `fy_decky_rules`, `fy_decky_update`, `fy_frontend`, `fy_plugins`, `fy_rooms` |
| `fy_decky_manager.py` | Turns it on and off, and remembers which copy is installed. | `fy_decky_rules`, `fy_decky_runtime`, `fy_plugins` |
| `fy_decky_package.py` | Checks a downloaded copy and puts its files in place. | `fy_decky_rules`, `fy_plugins` |
| `fy_decky_rules.py` | Says whether the files, records and saved state of Decky support are sound. | - |
| `fy_decky_update.py` | Moves it to a newer version, or back to the one before. | `fy_decky_rules`, `fy_decky_runtime`, `fy_pkg`, `fy_rooms` |
| `decky_runtime/__init__.py` | Marks the folder as a package. Starts nothing. | - |
| `decky_runtime/runtime.py` | The one way in to everything below. | `decky_runtime/catalog`, `decky_runtime/code`, `decky_runtime/compat`, `decky_runtime/icon_text`, `decky_runtime/own_files`, `decky_runtime/renewal`, `decky_runtime/stand_ins`, `decky_runtime/steam`, `fy_catalog`, `fy_decky_runtime`, `fy_rooms` |
| `decky_runtime/catalog.py` | Answers the Decky Store page: the list, looking inside a package, and starting an import. | `decky_runtime/compat`, `decky_runtime/feed`, `decky_runtime/headers`, `decky_runtime/install`, `decky_runtime/package`, `decky_runtime/programs`, `decky_runtime/runtime`, `decky_runtime/scripts`, `decky_runtime/update`, `fy_catalog`, `fy_catalog_install`, `fy_hold`, `fy_net`, `fy_pkg`, `fy_store` |
| `decky_runtime/feed.py` | Reads Decky's public list of plugins and checks it. | `fy_catalog` |
| `decky_runtime/importer.py` | Turns a Decky package into a Framey plugin, keeping the original files. | `decky_runtime/catalog`, `decky_runtime/compat`, `decky_runtime/headers`, `decky_runtime/package`, `decky_runtime/programs`, `decky_runtime/scripts`, `decky_runtime/wrapper`, `fy_catalog`, `fy_pkg` |
| `decky_runtime/wrapper.py` | Writes Framey's own files around an imported Decky plugin. | - |
| `decky_runtime/renewal.py` | Gives plugins imported by an earlier version today's wrapper files. | `decky_runtime/compat`, `decky_runtime/programs`, `decky_runtime/wrapper`, `fy_decky_runtime`, `fy_pkg` |
| `decky_runtime/package.py` | A downloaded Decky package: its limits, its fingerprint and the room it needs. | `fy_catalog`, `fy_fetch`, `fy_net`, `fy_pkg` |
| `decky_runtime/scripts.py` | Decides which scripts of a checked Decky package may run. | - |
| `decky_runtime/headers.py` | Tells from a file's first bytes which processor a program is made for. | - |
| `decky_runtime/compat/decky-door.js` | A page's way to the programs of its own plugin: what it asks of localhost goes through the door in the plugin's helper (decky_door.py). | - |
| `decky_runtime/compat/decky_door.py` | The way from a Decky plugin's page to the programs of its own plugin, which listen on this headset. | `compat/decky_streams` |
| `decky_runtime/translate.sh` | translate.sh PROGRAM ARGUMENT...: runs a plugin's program for PC processors through FEX, the translator that Steam brings for games. | - |
| `decky_runtime/7z.sh` | 7z.sh x\|e -y -oFOLDER ARCHIVE: what Decky plugins ask of `7z`, done by SteamOS's bsdtar. Lent by `compat/decky_backend.py` where there is no real one. | - |
| `decky_runtime/programs.py` | Decides which programs of a Decky package may run here, and brings the ones it lacks. | `decky_runtime/headers`, `decky_runtime/package`, `decky_runtime/scripts`, `fy_catalog`, `fy_net` |
| `decky_runtime/stand_ins.py` | Gives a reviewed plugin's helper the folders of a Steam Deck. | - |
| `decky_runtime/install.py` | Says which plugin a file from Decky Loader is and what may not work, puts it in place and starts it, or leaves nothing behind. | `decky_runtime/feed`, `decky_runtime/importer`, `decky_runtime/package`, `decky_runtime/programs`, `decky_runtime/runtime`, `decky_runtime/update`, `fy_admin`, `fy_backends`, `fy_catalog`, `fy_install`, `fy_net`, `fy_pkg`, `fy_store`, `fy_update_words` |
| `decky_runtime/update.py` | Changes an imported plugin to another version, or brings the old one back with its settings. | `decky_runtime/install`, `decky_runtime/package`, `decky_runtime/runtime`, `fy_backends`, `fy_catalog`, `fy_catalog_install`, `fy_install`, `fy_pkg`, `fy_store`, `fy_update_keep`, `fy_update_words`, `fy_version_settings` |
| `decky_runtime/code.py` | Short permits to load a plugin's script files, for plugins made of several. | `decky_runtime/http`, `fy_access`, `fy_media`, `fy_plugins` |
| `decky_runtime/http.py` | A small server on the headset that hands those files to Steam's browser. | - |
| `decky_runtime/icon_text.py` | Finds the icon of a Decky plugin in its text and writes it anew as a small SVG, without running the plugin. | `decky_runtime/compat.decky_streams`, `decky_runtime/js_values`, `fy_image` |
| `decky_runtime/js_values.py` | Reads plain values out of a plugin's text: words, numbers, lists, objects, and the functions that only put those together. | - |
| `decky_runtime/own_files.py` | Framey itself gives a Decky plugin's page the plugin's own files: pictures, fonts, sounds, films, data. | `decky_runtime/compat`, `decky_runtime/wrapper`, `fy_access`, `fy_net`, `fy_plugins`, `fy_store` |
| `decky_runtime/client.js` | The way in for the page half. | - |
| `decky_runtime/frontend/known.js` | What is expected of each plugin in Decky's store: judged by reading its package, never a test. | - |
| `decky_runtime/frontend/report.js` | What a look inside a package found, written out, and the sentences about Decky plugins in general. | - |
| `decky_runtime/frontend/check.js` | Which version of a Decky plugin is looked at, and the check of its package. | - |
| `decky_runtime/frontend/expect.js` | What a person may expect of a Decky plugin on this headset, as the lines of its card and its details. | - |
| `decky_runtime/frontend/import.js` | Installing a Decky plugin, or another version of it: what is asked before, and the request to the service. | - |
| `decky_runtime/frontend/store.js` | What is special about Decky plugins on the Decky Store page: draws the page out of the four parts above. | - |
| `decky_runtime/compat/steam_door.py` | Finds helpers that change Steam's own pages by themselves, and keeps them closed for now. | - |
| `decky_runtime/compat/decky_flags.py` | Decides which Decky plugins may come in, from what they ask for and Framey's own two lists. | - |
| `decky_runtime/compat/decky_backend.py` | Decky's Python calls, for a plugin's backend. | - |
| `decky_runtime/compat/decky_calls.py` | Lets a call to a Decky backend take as long as it needs. | - |
| `decky_runtime/compat/decky-old-calls.js` | Answers the older way in which a page asked Decky's own server for something, by a name. | - |
| `decky_runtime/compat/decky_helpers.py` | The names of Decky's `helpers` that only few plugins take: accounts, folders, versions, a download, system services. | - |
| `decky_runtime/compat/decky_moves.py` | Moves a Decky plugin's older files to where the plugin looks for them now, so that nothing is lost. | - |
| `decky_runtime/compat/parts/click.py` | Lends plugins the one function of the Click library that they ask for. | - |
| `decky_runtime/compat/parts/watchdog/__init__.py` | Stands in for the watchdog library when the system has none. | - |
| `decky_runtime/compat/parts/watchdog/events.py` | What a plugin is told about a change in a folder. | - |
| `decky_runtime/compat/parts/watchdog/observers.py` | Watches a folder while a plugin asks for it. | `watchdog/events` |
| `decky_runtime/compat/decky_log.py` | Decky's logger, written to the plugin's Framey log. | - |
| `decky_runtime/compat/decky_patches.py` | One fix for one exact version of one plugin. | - |
| `decky_runtime/compat/program_ends.py` | Says in plain words why a program that Framey fetched ended badly, in its plugin's log. | - |
| `decky_runtime/compat/decky-host.js` | Runs one Decky plugin's page and joins the parts below. | - |
| `decky_runtime/compat/decky-frame.js` | The separate frame that page is drawn in, and its size. | - |
| `decky_runtime/compat/decky-place.js` | The place in Framey's window for the panel of a plugin that runs inside Steam. | - |
| `decky_runtime/compat/decky-notice.js` | The line above that page: that its helper is starting, that a part is missing, or that the page broke. Empty when all is well. | - |
| `decky_runtime/compat/decky-world.js` | Ends what a plugin leaves running in its window: timers, listeners, observers, object addresses. | - |
| `decky_runtime/compat/framey-view.js` | A small drawing engine that works like React. | - |
| `decky_runtime/compat/framey-view-props.js` | Puts a part's properties, styles and listeners onto its element, for that engine. | - |
| `decky_runtime/compat/decky-controls.js` | Framey's own versions of the buttons and fields that Decky plugins use. | - |
| `decky_runtime/compat/decky-buttons.js` | Offers by name what a controller's X, Y, Menu and B buttons would do on a plugin's page. | - |
| `decky_runtime/compat/decky-fields.js` | The smaller controls that need nothing from Steam, such as check boxes and progress bars. | - |
| `decky_runtime/compat/decky-tabs.js` | A row of titles with one page below it. | - |
| `decky_runtime/compat/decky-reorder.js` | A list a person can put in order. | - |
| `decky_runtime/compat/decky-looks.js` | Three parts of @decky/ui that need more than one element: the colour chooser, the carousel and the error frame. | - |
| `decky_runtime/compat/decky-icon.js` | Makes a still picture of a plugin's own icon, for Framey's list. | - |
| `decky_runtime/compat/decky-names.js` | Names that plugins look up: fixed lists of values, and the window to draw in. | - |
| `decky_runtime/compat/decky-dialogs.js` | Pop-up dialogs. | - |
| `decky_runtime/compat/decky-menus.js` | Pop-up menus. | - |
| `decky_runtime/compat/decky-sidebar.js` | Pages with a side menu. | - |
| `decky_runtime/compat/decky-routes.js` | Full pages that a plugin adds. They stay in its frame. | - |
| `decky_runtime/compat/decky-navigation.js` | Outside web links. | - |
| `decky_runtime/compat/decky-places.js` | Decky's `Navigation`, `Router` and Steam's links, as places that Framey opens after a press. | - |
| `decky_runtime/compat/decky-toasts.js` | Turns Decky's short messages into Framey notifications. | - |
| `decky_runtime/compat/decky-files.js` | Lets a Decky plugin ask for a file or folder, on the page of `fy-choose.js`. | - |
| `decky_runtime/compat/decky-bridge.js` | Carries a plugin's calls, events and downloads to Framey and back. | - |
| `decky_runtime/compat/decky-modules.js` | Loads plugins made of several script files. | - |
| `decky_runtime/compat/decky-assets.js` | Pictures packed in a plugin. | - |
| `decky_runtime/steam/room-pages.js` | Both of these for one plugin, under the names it knows from Decky. Gone with its room. | - |
| `decky_runtime/steam/kept-page.js` | What a plugin with `alwaysRender` has drawn, while its page is not shown: it rests in the room's hidden frame and goes on. | - |
| `decky_runtime/steam/part-views.js` | The shelf on which one plugin's searches look for Steam's parts: the names of styles, Steam's own sounds, the page it shows, news of sleep, wake and changed values, and an empty menu for plugins that need one to start. Only what Framey made, never Steam itself. Says in plain words what was not found, and ends its listeners with the room. | - |
| `decky_runtime/steam/style_names.py` | The names of Steam's styles, read from its installed files by a program of its own, once for each version of Steam. | - |
| `decky_runtime/steam/injector.py` | Decky's old part `injector`, by which a helper reaches Steam's pages. Lent only to a helper that imports it, after the question about Steam's windows, and only where Framey asks that question. | - |
| `decky_runtime/steam/decky_plugins.py` | Decky plugins as one kind of plugin in rooms: which files are their code, the script that only they need, and the address of their code. | `fy_backends`, `fy_plugins`, `steam/code`, `steam/compat`, `steam/own_files`, `steam/style_names`, `steam/wrapper` |
| `decky_runtime/steam/decky-room.js` | What a Decky plugin gets in its room: the same world as in Framey's window, drawn with Steam's own library. | - |
| `decky_runtime/compat/decky-streams.js` | Tells a plugin's page where its large files are, before the page opens. | - |
| `decky_runtime/compat/decky-sleep.js` | The part of SteamClient that tells when the headset sleeps and wakes, for a Decky plugin in Framey's window. | - |
| `decky_runtime/compat/decky_streams.py` | Hands those files, and files from the internet, to the page piece by piece, inside the plugin's own helper. | - |
| `compat/decky-source.js` | A helper for makers who move their Decky plugin to Framey by hand. | - |

## Plugins inside Steam

Framey's part for plugins that work in Steam's own page, for both kinds. `fy_rooms.py` is its front door, and only `ready.py` is loaded while no plugin needs it. What only Decky plugins need lies in `decky_runtime/steam/`.

| File | Job | Uses |
|---|---|---|
| `inside_steam/__init__.py` | Makes the folder importable. Empty but for its description. | - |
| `inside_steam/rooms.py` | The front door of plugins inside Steam's page: turns one on and off, asks first, brings them back after a restart, closes them all. | `fy_cdp`, `fy_config`, `fy_platform`, `fy_startup`, `inside_steam/answers`, `inside_steam/calls`, `inside_steam/health`, `inside_steam/home`, `inside_steam/line`, `inside_steam/page_code`, `inside_steam/ready`, `inside_steam/whose`, `inside_steam/window_scripts`, `inside_steam/words` |
| `inside_steam/in_step.py` | Opens and closes rooms as plugins are turned on, off or loaded anew, and has panels shown in Framey's window. | `fy_access`, `inside_steam/rooms`, `inside_steam/words` |
| `inside_steam/answers.py` | Keeps on disk what a person said yes to and what went wrong. | `fy_store` |
| `inside_steam/words.py` | Every sentence a person reads about plugins inside Steam, the first question included. | `inside_steam/home` |
| `inside_steam/home.py` | Reads from a plugin's code what it asks for of Steam, and so where a Decky plugin runs. | - |
| `inside_steam/shown.py` | Which code is this? A yes counts for the code that was shown, not for the name it stands under. | - |
| `inside_steam/ready.py` | The one switch: may plugins work inside Steam at all? Off for now. | - |
| `inside_steam/framey_plugins.py` | Plugins made for Framey as the other kind: the file that `steam` in plugin.json names, and what counts as their code. | `fy_plugins`, `inside_steam/home`, `inside_steam/shown` |
| `inside_steam/page_code.py` | The scripts Framey puts into Steam's page: one with the first room, and one with the first Decky plugin. | - |
| `inside_steam/line.py` | One line to Steam's page: questions, halting, and which script belongs to which plugin. | `fy_cdp` |
| `inside_steam/health.py` | The watcher: notices a freeze of Steam's page and ends it. Stays five minutes after one. | `inside_steam/line`, `inside_steam/whose` |
| `inside_steam/whose.py` | Finds out whose code holds Steam's page. Names a plugin only when its code provably does not come back. | - |
| `inside_steam/calls.py` | The other end: answers rooms through the same gate as Framey's window, and passes events on. | `fy_access`, `fy_backends`, `fy_calls` |
| `inside_steam/layout.js` | Knows Steam's present layout: finds the parts named in `layout-table.json` and tells renamed, doubled, missing and late ones apart. Only looks. | - |
| `inside_steam/room-host.js` | Keeps the rooms in Steam's page; removes the host of an older Framey. | - |
| `inside_steam/room-api.js` | Framey, as one room can reach it: helper, events, downloads, links, messages. | - |
| `inside_steam/pieces.js` | An answer from the internet of any size, for a plugin's page, as the browser's own Response: text(), json(), blob(), arrayBuffer(), or `body` piece by piece. | - |
| `inside_steam/runs.js` | Functions of a plugin's Python that its page runs by name, for as long as they take: in Framey's window (fy-work.js) and in a room inside Steam (room-api.js). | - |
| `inside_steam/careful.js` | Draws what plugins changed on a page of Steam. A mistake of theirs stays in there: it finds whose it was and draws the piece without that plugin. | - |
| `inside_steam/mistakes.js` | Says what a plugin did wrong in a drawing without an error that React could write to Steam's error reporter. | - |
| `inside_steam/quiet-parts.js` | Draws a plugin's parts inside Steam's page so that React never sees them fail. | - |
| `inside_steam/patch-list.js` | Changes functions of Steam for plugins, and undoes that for one plugin at a time. | - |
| `inside_steam/own-pages.js` | Pages of a plugin's own among Steam's: puts them into Steam's list, goes there and back. | - |
| `inside_steam/page-changes.js` | Plugins' changes to every page in Steam's two lists: one change in Steam for each page, all plugins behind it. | - |
| `inside_steam/page-entry.js` | One page of Steam's with plugins' changes: gives them the form that Decky's plugins know, and leaves out whoever fails. | - |
| `inside_steam/steam-menus.js` | Plugins' lines in the menu of a game. | - |
| `inside_steam/change-part.js` | Puts a function of Framey's around one part of Steam's page, only where that part stands now. | - |
| `inside_steam/left-behind.js` | What a plugin puts into Steam's page past its room (elements, listeners, values on the root): knows whose it is, and takes it out with the plugin. | - |
| `inside_steam/on-top.js` | Parts of plugins that are always on screen, each in a box of its own over Steam's main window. | - |
| `inside_steam/steam-windows.js` | Finds Steam's own windows by a name that people know, by one that Decky's plugins know, by Steam's key or by the title. The names stand only here. A page from the web is never among them. | - |
| `inside_steam/own-windows.js` | Steam's windows for a plugin made for Framey: `api.steam.windows`, `.style` and `.run`, with the way back of its code. | - |
| `inside_steam/window-scripts.js` | Runs a plugin's own code in one of Steam's windows, once `window_scripts.py` has allowed it. | - |
| `inside_steam/window-styles.js` | Puts the styles of plugins into Steam's windows and takes them out again. | - |
| `inside_steam/window_list.py` | Framey's own answer to a plugin that asks `localhost:8080/json` which windows Steam has. No address leads into Steam. | `fy_cdp`, `fy_net`, `fy_platform` |
| `inside_steam/window_scripts.py` | Decides whether a plugin may run its own code in Steam's windows, and keeps the answer. | - |
| `inside_steam/steam-tabs.js` | Tabs of plugins in Steam's side menu: the card that a button on Steam's bar opens on the headset. | - |
| `inside_steam/find-parts.js` | Searches what Steam or a plugin has drawn, within limits. | - |
| `inside_steam/room.js` | One plugin's room: its hidden frame, its things, and the six stages of its removal. | - |
| `inside_steam/framey-room.js` | What a plugin made for Framey gets in its room: a place on a game's page and a tab in the side menu. | - |
| `inside_steam/room-guards.js` | A failing part vanishes alone; everything a plugin gave to Steam can be cut in one step. | - |
| `inside_steam/steam-data.js` | A view of Steam's data for one room: reads at every depth, refuses changes in words, ends its listeners. | - |

## Examples

Small plugins to copy from. Each folder has a README.

| File | Job | Uses |
|---|---|---|
| `examples/hello-plugin/main.js` | The page of the smallest useful plugin: a slider and a greeting. | - |
| `examples/hello-plugin/backend.py` | Its backend: remembers the slider. | - |
| `examples/home-lamp/main.js` | The page of a plugin with one lamp at home and one button. | - |
| `examples/inside-steam/steam.js` | A line on the page of every game and a tab in Steam's side menu. | - |
| `examples/inside-steam/main.js` | Its page in Framey's window: one sentence. | - |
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
| `tools/pack_cards.py` | Joins the cards in `starters/` into `starters/cards.jsonl`, the one file that people download and Framey reads. | `fy_starters` |
| `tools/pack_core.py` | Writes `core-files.txt`, the list of files that make up Framey, and builds its package. | - |
| `tools/pack_decky_runtime.py` | Builds the Decky support download. | - |
| `tools/maps.py` | Checks this page and the API map against the code. | - |
| `tools/words.py` | Checks Framey's other languages, says what they still miss, and writes a made-up one for the tests. | `fy_language` |
| `tools/baseline.py` | Measures how heavy Framey is: at rest, when it starts, and as a download. | - |
| `tools/check.py` | Runs everything Framey needs to pass before a change is shared. | - |
| `tools/check_runner.py` | Runs check commands side by side, each in a test room of its own (tests/offline.py). | - |
| `tools/discover.py` | Finds every test file in the repository, wherever it is, so that none can be forgotten. | - |
| `tools/download.py` | Builds the copy of Framey that people download, to see what is in it. | - |
| `tools/outside.py` | The few tests that cannot run in the test room (tests/offline.py), each with the reason. | - |
| `tools/pretend_steam.py` | Stands in for Steam: two pages, on a free local port, that accept Framey's window and button. | - |
| `tools/resting.py` | Measures Framey's service while nobody uses it: its window is in Steam, closed and idle. | - |
| `tools/structure.py` | Checks the shape of the repository: file lengths, the download, shared copies, the core list, and that every test file is one that runs. | `fy_core_layout` |
| `tools/list_upkeep.py` | Asks GitHub which projects on Framey's list were closed and from which day each copy is, and writes both into the list. | `fy_catalog_format` |
| `tools/list_version.py` | Keep the older versions of a plugin on a Store list, so that people can choose them. | `fy_catalog_format`, `fy_catalog_versions` |
| `tools/look_at.py` | Looks at a plugin for the Store: every check that needs nobody, in one command, who read its code, and the page about it. | `fy_catalog_notes` |
| `tools/look_browser.js` | The made-up page that a plugin is opened in, spoken to as Steam's page is. | - |
| `tools/look_checks.py` | What can be said about a plugin's package without running anything of it. | `fy_catalog_notes`, `fy_old_plugins`, `fy_pkg` |
| `tools/look_inside.py` | Opens one plugin in a real Framey whose page is made up. Runs only in the closed room. | - |
| `tools/look_open.py` | Opens and closes somebody's plugin where it can reach nothing: the one check that runs its code. | - |
| `tools/look_page.py` | Makes `docs/looked-at.md` from the list and what was written down. | - |
| `tools/closed_check.py` | Goes slowly through Decky's list and names every plugin that Framey would call no longer looked after. | `fy_github` |
| `eslint.config.mjs` | Rules for the check on mistakes in page scripts. | - |
| `playwright.config.mjs` | How the window is tested in a browser. | - |
| `types/framey.d.ts` | Types for a plugin's page. | - |
| `types/framey-decky.d.ts` | Types for Framey's own page of Decky's store, not for plugins. | - |
| `types/framey-ui.d.ts` | Types for the controls that load on use. Part of `types/framey.d.ts`. | - |
| `types/framey_api.pyi` | Types for a plugin's backend. | - |
| `types/framey-development.d.ts` | Types used only while checking Framey's own page code. | - |
| `types/fy_decky_catalog.pyi` | Types used only while checking the Decky Store code. | - |

## Who owns which data

Only the owner writes it. Everyone else asks the owner. The map check fails if an owner's code stops mentioning its file.

| What | Owner | Where |
|---|---|---|
| Which plugins are off, hidden, quiet, frozen, pinned, renamed or reordered, and your preferences | `fy_state.py` | `~/.config/framey/settings.json` |
| Store source and saved listing | `fy_catalog_feed.py` | `~/.config/framey/catalog.json` |
| Saved Store pictures | `fy_pictures.py` | `~/.local/state/framey/.store-pictures` |
| Drawn icons of Decky plugins | `fy_pictures.py` | `~/.local/state/framey/.decky-icons` |
| Answers from GitHub about projects | `fy_maint.py` | `~/.config/framey/maint.json` |
| How often Steam's page broke lately, and which plugins ran well before | `fy_way_out.py` | `~/.config/framey/steam-page.json` |
| Which plugins the card in Steam removed, until somebody has read it in Framey's window | `fy_steam_error.py` | `~/.config/framey/removed-by-card.json` |
| Which plugins are off only while the card looks for the one behind an error | `fy_card_search.py` | `~/.config/framey/card-search.json` |
| Which versions of a plugin were there when Steam's page broke | `fy_card_update.py` | `~/.config/framey/broke-steam.json` |
| Which plugins the card in Steam has turned off for an update, so that the next start knows them if Framey ends | `fy_card_update.py` | `~/.config/framey/settings.json`, `card_update` |
| Which plugins were used last, and whose start by itself went wrong | `fy_early.py` | `~/.config/framey/early.json` |
| Whether Decky support is on, and which copy | `fy_decky_manager.py` | `~/.config/framey/decky-runtime.json` |
| Saved Decky listing | `decky_runtime/catalog.py` | `~/.config/framey/decky-catalog.json` |
| A plugin's log | `fy_store.py` | `~/.local/state/framey/<id>/plugin.log` |
| What a crashing backend printed | `fy_backend_process.py` | `~/.local/state/framey/<id>/worker.err` |
| How a plugin's version was obtained | `fy_pkg.py` | `~/framey/plugins/<id>/.identity.json` |
| Which Store entry a plugin came from | `fy_catalog_install.py` | `~/framey/plugins/<id>/.catalog.json` |
| What each card in "Make your own" says and shows | `fy_starters.py` | `starters/cards.jsonl` |
| Which devices at home a plugin may use | `fy_devices.py` | `~/.config/framey/home-devices.json` |
| Which files and folders a person picked for a plugin | `fy_picked.py` | `~/.config/framey/picked.json` |
| Plugins that are still being made | `fy_own.py` | `~/framey/plugins/TEST/<id>` |
| Framey's own words in other languages | `fy_language.py` | `~/framey/words` |
| Whether developer mode is on, and whether Framey starts without plugins | `fy_switches.py` | `~/.config/framey/developer` and `safe` |
| Whether remote access and Developer Mode were on at the last look, whether Framey asked for it, and whether that is still news | `fy_remote.py` | `~/.config/framey/remote-access.json` |
| Which tests on a real headset are on record | `fy_catalog_notes.py` | `catalog/frame-notes.json` |
| How each listed version was looked at | `tools/look_at.py` | `catalog/looked-at.json`, and with the saved list on the headset |
| Your own fan profiles, and the one you chose | `modules/fan/backend.py` | `~/.config/frame-fan/fan-profiles.json` and `fan.json` |
| The fan profile that runs now | `modules/fan/fan-apply.py` | `/etc/frame-fan/fan/applied.json` |

A plugin's own settings are in `~/.config/framey/plugins/<id>/settings.json`. The plugin decides what is in them; `fy_store.py` reads and writes them safely.

You write three files yourself, and Framey only reads them: `loader.json`, `developer` and `safe`, all in `~/.config/framey/`.

**In memory only:** page tokens, open connections, the list of failed plugins and which page shows the window are held by `framey.py`. They are lost on a restart, on purpose.

**Private data.** Plugin settings and logs can hold anything the plugin put there. Nothing is sent anywhere unless you send a report. Diagnostics and reports hide known private paths, but read them before sharing.

## Which check to run

| You changed | Run |
|---|---|
| One Python module or page script | `python3 tools/check.py style python js -k 'style\|<name>'` |
| How the window looks or moves | `python3 tools/check.py browser` |
| Plugin API or types | `python3 tools/check.py style` |
| A card in `starters/` | `python3 tools/pack_cards.py` |
| The list of files in Framey | `python3 tools/pack_core.py --write-manifest`, then `python3 tools/maps.py --write` |
| Decky support | `python3 tools/check.py -k decky` |
| Anything, before you call it done | `python3 tools/check.py` |

Set-up for these is in [docs/development.md](docs/development.md).
