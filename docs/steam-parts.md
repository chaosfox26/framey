# What we know about Steam's insides

For people who want Framey, or a Decky plugin on Framey, to use one more part of Steam. It lists what was found by looking in Steam on one Steam Frame in October 2026. Valve promises none of it, and any update can change it. What Framey uses today, and what to do after an update, is in [SteamOS updates](steamos-updates.md).

How sure we are:

- **Read:** the value was really read.
- **Seen:** it is there, and we read Steam's own code that uses it. Nobody has called it.
- **Name only:** something with this name is there. Nothing more is known.
- **Not found:** we looked and it was not there.

Nothing here was changed, switched or listened to. So a "Seen" or "Name only" is a place to start, not proof that it works.

## Games

| Part | Sure? | What to know |
|---|---|---|
| `appStore.allApps` | Read | The games Steam is showing, not every game owned. It was in Steam's full window. The [targets](plugins.md#injection-targets) `main` and `bar` did not have it |
| `appStore.GetAppOverviewByAppID` | Seen | One game, or nothing |
| `appid` and `gameid` of a game | Read | Two different numbers. Never use one for the other, least of all for a game added by hand |
| The four `*_compat_category` numbers | Read | For Deck, SteamOS, Steam Machine and Steam Frame. They are not ProtonDB ratings, and what each number means was not confirmed |
| `SteamClient.Apps.SetAppLaunchOptions` | Seen | Changes a game's launch options |
| `collectionStore` | Seen | Saving a new collection can delete another one with the same name |
| Which game is running | Not found | There is no simple value to read. Steam keeps it in a part that we could not reach |

## What has focus

| Part | Sure? | What to know |
|---|---|---|
| `FocusedAppWindowStore`, four `GetFocused…` functions | Read | Only in the shared page. All four were empty |
| `SteamClient.OpenVR.RegisterForVRSceneAppChange` | Name only | From its name, it should tell when the VR game changes |

"Nothing has focus" does not mean that no VR game is running.

## Being told when something happens

All of these are **Seen**. How to stop listening again matters most: a plugin that cannot stop keeps running after it is turned off.

| Tells about | Part | How to stop |
|---|---|---|
| A game starts or ends | `SteamClient.GameSessions.RegisterForAppLifetimeNotifications` | Not known |
| A game's record changes | `SteamClient.Apps.RegisterForAppOverviewChanges` | Not known |
| A game's details | `SteamClient.Apps.RegisterForAppDetails` | `unregister()` on what it returns |
| Steam's menu over a game | `SteamClient.Overlay.RegisterForOverlayActivated` | `unregister()` on what it returns |
| Downloads | `SteamClient.Downloads.RegisterForDownloadItems` | Not known |
| Volume | `SteamClient.System.Audio.RegisterForDeviceVolumeChanged` | Not known |
| Controller buttons | `SteamClient.Input.RegisterForControllerInputMessages` | `unregister()` on what it returns |

**Not found:** `SteamClient.System.RegisterForOnResumeFromSuspend`, which would tell about waking from sleep. Steam uses a part of its own for that, and we could not reach it.

## Controllers

**Not found:** `RegisterForControllerStateChanges`, `GetControllerState`, `GetControllerList` and `GetConnectedControllers`. Do not treat button messages as a replacement: they say what was pressed, not what is held now.

`SteamClient.Input.ControllerKeyboardSetKeyState` is **Seen**. It presses and releases a key, so a plugin must release every key it pressed, also when it fails.

## Steam's own pages

**Not found:** a public `Router`, a list of Steam's modules, React, or anything of Decky's. The usual places for a badge on a game, on its page or in the library, were not in the page we looked in. The library's own windows were not looked at.

`SteamClient.BrowserView` is **Seen**. No view was made.

## SteamVR

Framey uses `IVROverlay_027`. Version 028 has its functions in another order, so a number from one must never be used with the other. SteamVR's published header also lists functions that say which scene is running. Whether they work on the headset was not tried.

## The headset itself

| Part | Sure? | What to know |
|---|---|---|
| Processor and Python | Read | ARM64 ("aarch64"), Python 3.12 |
| `aiohttp`, `psutil`, D-Bus and GObject for Python | Seen | Installed. Not loaded or tried |
| The list of sound outputs | Read | Volume and mute are in it. Changing them was not tried |
| Notifications of the desktop | Read | What the service says it can do. None was sent |
| Music players (MPRIS) | Not found | No player was running, so this says little |

## Before you use one

1. Name the plugin function that needs it.
2. Find out what it returns when there is nothing, and how to stop it.
3. Try it on a headset, and write down what you saw. That it exists is not enough to say that it works.
