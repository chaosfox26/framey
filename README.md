<p align="center"><img src="icon.svg" width="128" height="128" alt="Framey icon"></p>

# Framey

Framey adds plugins to the Steam Frame. It puts an icon on Steam's bottom bar. Press it to get your plugins, a store for more, and a few settings, in one small window made for VR.

> **Framey is an AI-made project, developed using AI coding tools.**
>
> **Framey was inspired by [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) and its contributors’ work making Steam Deck customization accessible through plugins. We gratefully acknowledge that inspiration. Framey is independent of Decky Loader and is not affiliated with or endorsed by it.**

Framey is unofficial and independent of Valve.

This is the version in development, on the branch `experimental`; the Framey App installs the released one, which looks different and has no online Store. To get this version, [install it by hand](docs/using.md#install-by-hand).

## Install it

1. On the headset, open Steam **Settings > System** and turn on **Enable Developer Mode**.
2. Open **Developer** in the left menu, scroll to the bottom and choose **Set User Password**.
3. On your computer, download the [Framey App](https://github.com/chaosfox26/framey-app/releases) and run it.
4. Enter the headset's address (normally `frame`) and that password, then press **Install / Update**. If SteamVR is running, it restarts at the end.
5. Put the headset on and press the Framey icon on Steam's bottom bar.

No computer app for you? [Install it by hand](docs/using.md#install-by-hand).

## Add a plugin

1. Press the Framey icon and open **Store**.
2. Pick a plugin, then **Install**.
3. Read who made it, then **Install** again. It appears under **Plugins**.

Plugins can do anything you can do on the headset, so only add ones you trust.

One to start with: [Battery Limit](https://github.com/EpicGazel/frame-battery) by EpicGazel stops charging at a level you choose, which is easier on a battery that is often plugged in. It is in the Store.

## Make a plugin

A plugin is a small folder: a text file about it, one JavaScript file, and Python if you need it. There is nothing to build. The [quickstart](docs/developer-quickstart.md) gets one running in a few minutes.

## Find your way

| I want to | Read |
|---|---|
| Use Framey, or fix a problem | [Using Framey](docs/using.md) |
| Use plugins made for Decky Loader | [Decky plugins](docs/decky.md) |
| See what a SteamOS or Steam update can change | [After an update](docs/steamos-updates.md) |
| Make my first plugin | [Quickstart](docs/developer-quickstart.md) |
| Look up what a plugin can do | [Plugin reference](docs/plugins.md) and [API map](API_MAP.md) |
| Work on Framey itself | [Development](docs/development.md) and [code map](CODE_MAP.md) |

## Good to know

- It runs as your own user. A plugin can ask for administrator rights: they are a switch on its card, off at first, with an orange warning. It needs Python 3 and nothing else, and both are already on the headset.
- It keeps the version you had before, for itself and for each plugin, so an update can be undone.
- One broken plugin does not stop the others. That keeps faults apart. It is **not** a security sandbox.
- It lives in your home folder, which a SteamOS update does not replace.
- It reaches Steam through Steam's own debug port on the headset (`127.0.0.1:8080`). If an update changes something Framey relies on, Framey says so where it can. [What happens then](docs/steamos-updates.md).

## The parts of Framey

| Part | Where it is |
|---|---|
| Framey: the window, the Store and everything plugins use | This repository |
| Fan Control, an optional plugin for the headset's fan | This repository, in [`modules/fan`](modules/fan) |
| The Framey App, which installs both from your computer | [framey-app](https://github.com/chaosfox26/framey-app) |

Fan Control has a part that runs as administrator, so the App installs it only from a signed release. Those releases are published in [frame-fan](https://github.com/chaosfox26/frame-fan).

## Thanks

The idea of a small loader with plugins, a store and settings comes from [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader). Thank you to its maintainers and contributors.

Framey is its own implementation, not a port. Decky Loader's public source was read for reference, so this is not a clean-room project. Please send Framey problems to [Framey](https://github.com/chaosfox26/framey/issues), not to Decky or to a plugin's author. Keep the licences and credits of any plugin you adapt.

## Licence

GNU General Public License, version 2 only (GPL-2.0-only). See [LICENSE](LICENSE).
