# After a SteamOS or Steam update

**You only need this page if you maintain Framey.** Nobody else has to check or do anything after an update.

Framey runs beside Steam and uses parts of it that Valve can change at any time. This page says what to check after an update, what to do when something is wrong, what Framey does by itself, and where to fix it.

## What to check

**1. The files.** This needs Framey's source folder: the one that has both `framey.py` and a `tools` folder in it. The installed copy in `~/framey` does not include the tool.

- On the headset, switch to the desktop and open Konsole, the terminal app.
- Go to the source folder with `cd` and its path, for example `cd ~/framey-source`.
- Run this. It takes up to a minute, only reads files, never connects to Steam and changes nothing:

  ```
  python3 tools/check_steam.py
  ```

Every line should start with `ok`. That means the name or file is still there, not that it still behaves the same, so do the next steps too.

**2. The button.** Framey's button is in Steam's bottom bar.

**3. A click** opens the launcher above the bar. If Framey opens inside Steam instead, a message says why.

**4. A tool**, such as Fan Control, opens beside Steam's window.

**5. After Steam restarts**, the button comes back and a click opens the launcher again.

**6. The log**, if any step went wrong. In Konsole:

```
journalctl --user -u framey -b | grep "steam check"
```

Each line names what was missing or changed, with the SteamOS, SteamVR and Steam versions. No lines means Framey noticed nothing. A line with `window_lost` from the moment SteamVR was closed or restarted is ordinary.

## What to do after `MISSING`

Nothing on the headset needs repairing by hand, and Framey still opens inside Steam in most cases.

1. Open Framey and look for an update in Settings.
2. If there is none, send the output of steps 1 and 6 to whoever maintains Framey. It holds version numbers and fixed names, nothing personal.
3. Do not rename or restore Steam's files. The next Steam update would undo it.

| Line | What it means for you |
|---|---|
| `Steam's page scripts` | Steam's files are laid out in a new way, so the names could not be checked. Framey may still work: go on with step 2 |
| `Names inside Steam's pages` | The names listed are gone. The tables below say what each one is used for |
| `Steam's debug switch` | Framey cannot reach Steam at all, so it cannot open. An empty file that switches this on, `.cef-enable-remote-debugging`, is gone from Steam's folder. Ask whoever maintains Framey before adding it |
| `SteamVR's library`, `SteamVR's window interface` | Framey opens inside Steam instead of in its own window |
| `Link opener` | Web links in Framey do not open |
| `Remote access` | **Settings > Advanced > Remote access** says "Not known". Remote access itself is not touched |
| `Turning remote access on` | Framey cannot turn it on, and that page says how to do it in Steam |

`avatar`, the picture in Steam's bottom bar, is used in several places in Steam. The tool notices when all of them change, not when only the bar does. Step 2 covers that.

## What Framey does by itself

A press on the button ends in an open Framey, or in a short sentence at the button that says why not and what to do. It stays for 15 seconds, or until Framey opens or the button is pressed again.

| What went wrong | What happens | What you are told |
|---|---|---|
| Steam's window maker, SteamVR's file or its window interface is gone | The first click opens Framey inside Steam | Once: "Framey opened inside Steam", and why |
| Steam's shared page is missing or does not answer; SteamVR does not answer, or does not show Framey's window; Framey's page does not load in it | The first click fails, since Steam may still be starting. The second opens Framey inside Steam | At the button: why, and "Press again." Then the same as above |
| Framey's window opens, then closes by itself | The button goes dark. If it happens twice, Framey opens inside Steam by itself, but not while Steam's menu is closed | At the button: "Framey's window closed by itself. Press again." Then the same as above |
| Steam has just started and is still loading | The click fails. Press again in a moment. A second click in Steam's first minute can open Framey inside Steam | "Steam is still starting" |
| Opening takes long, up to 12 seconds | The button pulses until Framey is open or has given up | "Opening Framey" at the button |
| A SteamVR call hangs, SteamVR's library crashes, or SteamVR ends its programs when it quits | Only a small helper process is lost. The next click starts a new one | "SteamVR did not answer", if it was during a click |
| SteamVR is off | The click fails. Framey never starts SteamVR | "Framey cannot connect to SteamVR" |
| The record of the app in front is gone | Everything except plugins that ask which app has focus | The plugin gets an error code |
| SteamVR has no window of Steam's, or gives it no usable place | A page opens above Steam's bar instead of beside Steam. One that is already open moves there after three looks, about three seconds. Without the bar too, it does not open | Only when it does not open: "Framey cannot find Steam's window. Press again." |
| SteamVR says that Steam's menu is closed while the button is pressed | Framey stays hidden until SteamVR says that the menu is open | "SteamVR says that Steam's menu is closed. Press again." |
| Framey opens inside Steam while an app is in front | It is open, but the app may hide it | "Framey is in Steam's main window, which your game may hide." |
| Steam's app list is gone | Everything except plugins that read app details | The plugin gets an error code |
| The link opener is gone | Everything except links | A message at the link |
| Steam draws its error box in another way | Everything. Framey only no longer notices that error, or says "Press Refresh in Steam" instead of pressing it | Nothing |
| Steam no longer takes messages | They wait for Framey's window and are shown there | The plugin gets the code `messages_gone` |
| Steam no longer looks at `read` when a message is pressed, or has no list | Text and picture arrive | A press on a message does nothing, or it is not in the list |
| Steam no longer opens its own addresses | Everything except plugins that open a place in Steam | The plugin gets the code `place_gone` and a sentence to show |
| Steam's bottom bar has a new name | After 60 seconds Framey opens once inside Steam (`fy_way_in.py`) | "Framey's button is missing", and why |
| Steam's bottom bar has a new shape | After 60 seconds the button appears in a free spot of the same bar. It never covers anything of Steam's: without a free spot, Framey opens once inside Steam | "Steam's bar has changed. Framey's button is here for now." |
| Steam's main page or its debug port is gone | Nothing on screen; the service keeps running | The log only |

While Framey is inside Steam, a click tries its own window again after 1 minute, then 2, then 4, up to once an hour. When Steam or SteamVR has started again since, the next click tries at once and older failures no longer count. A window has to last 10 seconds before earlier failures are forgotten. Nothing runs in between: both are worked out at the next click or failure.

If you start Framey by hand and it is killed while a SteamVR call hangs, the helper process can be left over. Find its number with `pgrep -af fy_overlay_helper` and end it with `kill NUMBER`. That is safe at any time: at worst Framey's window closes, and the next click starts a new helper. When Framey runs as a service, the system ends the helper itself.

## Where to fix it

| Changed | Fix |
|---|---|
| Any name, address, title, file or version in the tables below | `fy_platform.py`, then every copy that `tests/test_fy_platform.py` names |
| How Steam's window maker behaves | The page script in `fy_overlay_browser.py` |
| SteamVR's overlay version | `OVERLAY_INTERFACE` **and** `OVERLAY_SLOTS` in `fy_platform.py`, together, from the header of that exact version. Then the types in `fy_overlay.py` |
| Shape of one of Steam's messages | The page script in `fy_steam_messages.py` |
| Shape of an app record, the focus record or a download | The page scripts in `fy_steam_data.py` |
| When Framey gives up on its own window | `fy_panel_trouble.py` |
| Words shown to the person | `CHECKS` and `WINDOW_PROBLEMS` in `fy_platform.py` |

Some files keep their own copy of a fact, because they must work even when `fy_platform.py` is broken: the loader (`framey.py` and its parts), `fy_dev.py`, `fy_report.py` and `decky_runtime/code.py`. The test reads every Python file and fails when any copy disagrees. `fy_dev.py` and `fy_report.py` use their copy only when `fy_platform.py` is missing.

Status, 28 December 2026: the names were checked against SteamOS 0.5.12 and Steam's beta of that month, and all were present. The behaviour above is tested with stand-ins. None of it has been tried against live Steam.

## What Framey assumes

### Steam's pages

| Assumption | Value today | Used for | Also in |
|---|---|---|---|
| Steam's debug port | `127.0.0.1:8080`, owned by the same user, `/json` gives the page list | Everything on screen | The loader, `fy_dev.py` |
| The port is switched on by a file | `.cef-enable-remote-debugging` in Steam's folder | Everything on screen | Nothing in this repository creates it |
| Address of Steam's own pages | `https://steamloopback.host` | Shared page, Steam data for plugins | The loader, `decky_runtime/code.py` |
| Title of the shared page | `SharedJSContext`, or one of the three others Decky accepts | Creating Framey's window | |
| Name of the main window | `vrOverlayKey=valve.steam.gamepadui.main` | Panel inside Steam, placing pages | The loader, `fy_dev.py` |
| Name of the bottom bar | `vrOverlayKey=valve.steam.gamepadui.bar` | Framey's button, placing the launcher | The loader, `fy_dev.py` |
| Shape of the bottom bar | An `img.avatar` inside an element at least 200 pixels wide | Where the button goes | `bar.js` |

### Steam's translator for PC programs

| Assumption | Value today | Used for | Also in |
|---|---|---|---|
| Where Steam keeps FEX | `~/.local/share/Steam/steamapps/common/FEX-Emu/usr/bin/FEX` | Six Decky plugins with a PC program | Only `decky_runtime/translate.sh` |
| Where SteamOS keeps its PC libraries | `/usr/share/guestos/fex-mesa` | The same | The same |

When one of the two is missing, such a plugin is not installed, and one that is there says so in its log. Nothing else depends on it.

### Objects inside Steam's pages

| Object | What Framey needs from it | Used for |
|---|---|---|
| `window.g_PopupManager` | A `CreatePopup` function on its constructor, returning `popup` and `element` | Framey's window |
| `strVROverlayKey` | The option that names Framey's window for SteamVR | Framey's window |
| `popup.SteamClient.Window` | `ShowWindow`, `HideWindow`, `Close` | Framey's window |
| `window.FocusedAppWindowStore` | Four functions: `GetFocusedAppID`, `GetFocusedWindowID`, `GetFocusedOverlayAppID`, `GetFocusedOverlayPID` | The words when Framey opens inside Steam during a game; plugin `focus` reads |
| `window.appStore`, `SteamClient.Apps` | `allApps` list, `GetAppOverviewByAppID` | Plugin app reads |
| `SteamClient.URL` | `ExecuteSteamURL`, which opens a `steam://` address | Plugins that open a place in Steam |
| Steam's own addresses | Links such as `open/library/details/` and `open/settings/`, and pages such as `/library/collection/`. All are in `PLACES`; `tools/check_steam.py` looks for each | The same |
| `window.collectionStore` | `GetCollection` | Saying that a collection is not there |
| `window.SteamUIStore.WindowStore` | `VRGamepadUIMainWindowInstance` or `GamepadUIMainWindowInstance`, and in it `m_history` | Seeing whether the place opened. Without it Framey says it does not know |
| The same window | `Navigate`, `NavigateBack`, `MenuStore.OpenMainMenu`, `MenuStore.OpenQuickAccessMenu`, `VRDashboardBarWindow`, `VRDashboardBarPopups`, and `SteamUIStore.OpenPowerMenu` | Places that have no link, the menus and the way back |
| The quick access card | In what React drew on the bar, the one part with `refBarPopupHandle` whose `popupContents` has `showHeaderAndFooter: false` | Opening that card |
| `window.NotificationStore` | `ProcessNotification`, with Steam's numbers for a general message (`MESSAGE_KIND` 31 and `MESSAGE_TYPE` 10). `fnTray` puts them into Steam's list, `GetNotificationsInTray` and `rtMenuFirstViewed` say what is there and was seen, `RemoveGroupFromTray` takes out what a removed plugin had said, and `GetNotificationTargets` holds the sounds. `tools/check_steam.py` finds the names, not the numbers, nor `read` | Messages from plugins while Framey is closed |
| `window.settingsStore` | `settings`, and in it `bIsValveEmail`. Only in the shared page | The switch for makers that shows Valve's own menus (`fy_inside.py`) |
| App records | `appid` and four `*_compat_category` numbers | Plugin app reads |
| Steam's own pages: home, the library, a game, search, settings and all others in its two lists | The addresses, and the signs by which Framey knows the row of games, the library's tabs and the menu of a game. All in `inside_steam/layout-table.json`, and all looked for by `tools/check_steam.py` | Plugins that change a page of Steam's. Without a page or a sign the plugin goes on, and its page in Framey says what this Steam does not have |
| Steam's error box | The class `ErrorBoundary`, and in the box one link that is drawn with `cursor: pointer` ("Refresh" or "(x) Dismiss") | The card that names a plugin when Steam shows an error (`fy_steam_error.py`) |

### SteamVR and SteamOS

| Assumption | Value today | Used for |
|---|---|---|
| Overlay library | `/opt/steamvr/bin/linuxarm64/libopenvr_api.so` | Framey's window |
| Name of SteamVR's main program | `vrserver` | Noticing that SteamVR has started again. If it is renamed, Framey only waits longer |
| Kinds of SteamVR program | 3, "background", never starts SteamVR; 2, "overlay", may | Framey asks as 3 whether SteamVR runs, then connects as 2, in `fy_overlay_helper.py` and only while its window is open |
| Overlay interface | `IVROverlay_027`, with fixed positions in its function table | Framey's window |
| Link opener | `/usr/bin/xdg-open` | Links from plugins and reports |
| User service | `framey.service`, restarted with `systemctl --user` | Starting and updating |
| Key checker | `/usr/bin/ssh-keygen` | Checking signed updates |
| Remote access (SSH) | `sshd.service`; systemd's links in `/etc/systemd/system/multi-user.target.wants` and `/run/systemd/units`; `systemctl is-active` when the two disagree | Settings > Advanced > Remote access |
| Turning it on | `/usr/bin/steamos-polkit-helpers/steamos-enable-sshd`, which needs no password | The same |
| Steam's Developer Mode | `/etc/steamos-devkit-enabled` is there while it is on | Whether the message about remote access names Steam |
| Private folder | `XDG_RUNTIME_DIR` | Plugin backends |
| Process details | `/proc/net/tcp`, `/proc/self/status` | Port owner check, memory readings |

## What was found in Steam's files

- The names above are all still present in Steam's files. That shows the text is there, not that calling it works.
- Steam's folder also holds scripts that its page no longer leads to. They are left over from older versions and still hold the old names, so the check starts from `index.html` and ignores them. The current scripts use JavaScript's built-in module format. Framey looks up global objects, not bundler internals, so this change does not reach it.
- The installed SteamVR client still lists the table form of `IVROverlay_010` to `IVROverlay_028`, so version 027 is served beside newer ones. Slot positions differ between versions and must never be reused.

## What Valve and Decky have changed

**Reported by a source:**

- SteamOS 0.5 reached every Steam Frame on 1 December 2026, along with SteamVR 2.19. ([VR.org](https://vr.org/articles/steamos-0-5-steam-frame-all-users-47-changes-webxr-chromium-157-2026), linking [Valve's notes](https://store.steampowered.com/news/app/4165890/view/694278903563291555))
- The 0.5.12 beta of 16 December fixes some overlays that did not appear or did not receive input. ([GamingOnLinux](https://gamingonlinux.com/2026/12/steamos-0-5-12-beta-for-steam-frame-brings-improved-eye-tracking-accuracy-noise-and-latency)) Framey's window is an overlay, so check it on this version. Another report says this beta carries SteamVR 2.19.7. ([Linux Compatible](https://www.linuxcompatible.org/story/steamos-0512-beta-for-steam-frame-brings-steamvr-2197-and-eyetracking-fixes/))
- Decky Loader 4.0.0, 16 December, supports "new Steam Versions and Frame". ([releases](https://github.com/SteamDeckHomebrew/decky-loader/releases)) The pull request says it adds support for Steam built from ES modules, does not work on stable Steam, and that Frame support is very early and needs a lock screen PIN. ([#1019](https://github.com/SteamDeckHomebrew/decky-loader/pull/1019))

**How Decky survives updates**, from its [injector](https://raw.githubusercontent.com/SteamDeckHomebrew/decky-loader/main/backend/decky_loader/injector.py) and the [change for new Steam](https://github.com/SteamDeckHomebrew/decky-loader/commit/24082fe):

- It accepts four titles for the shared page: `SharedJSContext`, `Steam Shared Context presented by Valve™`, `Steam` and `SP`. It also checks the address. **Framey now does the same.**
- It keeps asking for the page list without a limit, waiting 1 or 5 seconds between tries. Framey asks every 5 seconds.
- It finds Steam's internal parts by what they look like, not by number, with help from its backend for the new module format. Framey avoids those parts and uses only global objects.
- It wraps its screens so a crash shows a recovery page naming the likely plugin.

**Guesswork, not established:**

- The four titles suggest Valve has renamed the shared page before. No source says so directly.
- No source was found for a change to port 8080, or for any removal of older overlay versions.
- Valve's own 0.5.12 page could not be read by the tool used, so that line rests on news sites.
